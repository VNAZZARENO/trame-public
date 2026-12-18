/* ==========================================================================
   Trame — P11-10 : MISE EN FORME CONDITIONNELLE DES TABLEAUX (moteur PUR, sans DOM ni réseau)
   Référence : 11 - PHASE 11.md (BUG FEATURES N°8) + POC V2 « 18 - TRAME_POC_Mise_en_forme_conditionnelle PHASE 11.html ».
   - Règles stockées À PART des styles d'origine : element.style.conditionalRules (liste ordonnée = priorité).
     Les styles de base (cellStyles, rowStyles, thèmes…) ne sont jamais modifiés ; le rendu calcule les styles effectifs.
   - Six types : sign, bars, permanent, threshold, rank, heat. Priorité PAR PROPRIÉTÉ (fill, color, bold, bar) : pour
     une propriété, la première règle active applicable qui la définit l'emporte ; une propriété non définie ne retire rien.
   - Valeurs : cell.value réelle (résultat de formule compris), jamais le texte affiché. Vides, textes, booléens, non finis
     et erreurs de formule exclus. Pourcentages ramenés en points (percentBasis 'fraction' → ×100), points de base en
     points de % (÷100), comme table-sort.js › keyOf : un seuil « 5 % » vaut 5 pour toute cellule en pourcentage.
   - Lignes d'en-tête déclarées (content.sort.headerRows) exclues des règles de valeurs.
   - Port Python STRICT : trame/mise_en_forme_conditionnelle.py (export PowerPoint) ; vecteurs communs dans les tests.
   ========================================================================== */
(function (DM) {
  'use strict';

  var TYPES = ['sign', 'bars', 'permanent', 'threshold', 'rank', 'heat'];
  var OPS = ['gt', 'gte', 'lt', 'lte', 'eq', 'neq', 'between'];
  var MATCHES = ['row', 'series', 'text', 'position'];   // P12-19 : « position » = n-ième ligne de données, indépendamment de la donnée qui l'occupe
  var SCOPES = ['cell', 'row'];
  var MAX_RULES = 50, MAX_N = 1000, MAX_TEXT = 500, MAX_POSITION = 100000;
  var HEX = /^#[0-9A-Fa-f]{6}$/, RULE_ID = /^[A-Za-z0-9_-]{1,64}$/;
  /* V144 (D1/D2) : AUCUNE tolérance relative. Chaque valeur est ramenée à son écriture décimale la plus courte (celle qui
     identifie le double de façon unique, identique en JavaScript et en Python), le changement d'unité est un décalage
     EXACT de la virgule (fraction ×100, points de base ÷100), puis la mantisse est bornée à 15 chiffres significatifs =
     précision décimale garantie d'un double IEEE 754 (DBL_DIG) : seuls les artefacts binaires (0,1 + 0,2 =
     0,30000000000000004, 17 chiffres) disparaissent ; tout écart réel représentable (1 000 000 000,5 ; 1e-10) demeure.
     Les comparaisons, ex æquo et statistiques portent ensuite sur ces nombres, à l'identique. */
  var SIG = 15;

  function obj(x) { return !!x && typeof x === 'object' && !Array.isArray(x); }
  function has(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
  function finite(v) { return typeof v === 'number' && isFinite(v); }
  function chars(s) { return Array.from(s).length; }   // V144 (D4) : longueurs en caractères (points de code), comme len() en Python
  function key(v) { return typeof v === 'string' && v.length > 0 && chars(v) <= 200; }
  function keyOrNull(v) { return v === null || key(v); }
  function clone(x) { return JSON.parse(JSON.stringify(x)); }

  /* --- valeurs ----------------------------------------------------------------------------------------- */
  function cellFormat(el, rk, ck) {
    var st = obj(el.style) ? el.style : {};
    var own = obj(st.cellStyles) && obj(st.cellStyles[rk]) && obj(st.cellStyles[rk][ck]) ? st.cellStyles[rk][ck] : {};
    var col = obj(st.columnStyles) && obj(st.columnStyles[ck]) ? st.columnStyles[ck] : {};
    return obj(own.format) ? own.format : obj(col.format) ? col.format : { kind: 'text' };
  }
  /** V144 : nombre décimal normalisé de v × 10^shift (shift entier : 2 = fraction → points, -2 = bps → points). */
  function normalize(v, shift) {
    if (v === 0) return 0;
    var m = /^(-?)(\d)(?:\.(\d+))?e([+-]\d+)$/.exec(v.toExponential());   // écriture la plus courte : d.ddd e±x
    var all = m[2] + (m[3] || ''), d = all.replace(/0+$/, '');
    var e = +m[4] - (all.length - 1) + (shift || 0) + (all.length - d.length);   // valeur = d × 10^e
    var exact = Number(m[1] + d + 'e' + e);   // V146 (D6) : valeur convertie avant l'arrondi à 15 chiffres
    if (d.length > SIG) {
      var up = d.charCodeAt(SIG) >= 53;   // 16e chiffre ≥ 5 : arrondi au plus proche, demi vers l'extérieur (signe à part)
      e += d.length - SIG;
      d = d.slice(0, SIG);
      if (up) {
        var a = d.split(''), i = a.length - 1;
        while (i >= 0 && a[i] === '9') { a[i] = '0'; i--; }
        if (i < 0) a.unshift('1'); else a[i] = String(+a[i] + 1);
        d = a.join('');
      }
    }
    var r = Number(m[1] + d + 'e' + e);
    // V146 (D6) : l'arrondi à 15 chiffres ne doit jamais créer de débordement (±1,79769313486232e308 > plus grand double) :
    // la valeur convertie exacte est alors conservée. Conversion elle-même hors des doubles (×100 au-delà de 1,8e308, ÷100
    // sous le plus petit double) : NaN = valeur non représentable, exclue comme les autres valeurs invalides (numeric).
    if (!isFinite(r)) r = exact;
    if (!isFinite(r) || r === 0) return NaN;
    return r;
  }
  /** V144 (D3) : famille d'unités d'une valeur : pourcentage (fraction, points, bps), devise (par code), nombre sans unité. */
  function family(f) {
    if (f.kind === 'percent' || f.kind === 'bps') return 'pct';
    if (f.kind === 'currency') return 'cur:' + (typeof f.currency === 'string' && f.currency ? f.currency : '?');
    return 'num';
  }
  /** { v (normalisé), scale: 'pct'|'plain', fam } ou null (vide, texte, erreur, non fini, booléen, date). */
  function numeric(el, row, ck) {
    var cell = row && obj(row.cells) ? row.cells[ck] : null;
    if (!obj(cell)) return null;
    if (obj(cell.formula) && (cell.formula.state === 'error' || cell.formula.error)) return null;
    var v = cell.value;
    if (typeof v !== 'number' || !isFinite(v)) return null;
    var f = cellFormat(el, row.rowKey, ck);
    if (f.kind === 'date') return null;
    var fam = family(f), pct = f.kind === 'percent' || f.kind === 'bps';
    var n = normalize(v, f.kind === 'bps' ? -2 : f.kind === 'percent' && f.percentBasis === 'fraction' ? 2 : 0);
    if (!isFinite(n)) return null;   // V146 (D6) : non représentable après conversion d'unité
    return { v: n, scale: pct ? 'pct' : 'plain', fam: fam };
  }
  function compare(v, r) {
    var a = normalize(r.a, 0), b = finite(r.b) ? normalize(r.b, 0) : null;
    switch (r.op) {
      case 'gt': return v > a;
      case 'gte': return v >= a;
      case 'lt': return v < a;
      case 'lte': return v <= a;
      case 'eq': return v === a;
      case 'neq': return v !== a;
      case 'between': return v >= a && v <= b;
    }
    return false;
  }
  function hexMix(a, b, t) {
    t = Math.max(0, Math.min(1, t));
    var out = '#';
    for (var i = 1; i < 7; i += 2) {
      var x = parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t;
      out += ('0' + Math.floor(x + 0.5).toString(16)).slice(-2);   // arrondi au plus proche (x,5 vers le haut), identique en Python
    }
    return out.toUpperCase();
  }

  /* --- validation (contrats.js et poc2.py appliquent la même) ------------------------------------------- */
  function validateStyle(s, w, push) {
    if (!obj(s)) { push(w + '.style : objet { fill, color, bold } attendu.'); return; }
    Object.keys(s).forEach(function (k) { if (['fill', 'color', 'bold'].indexOf(k) === -1) push(w + '.style : clé inconnue « ' + k + ' ».'); });
    ['fill', 'color'].forEach(function (k) { if (s[k] !== null && !(typeof s[k] === 'string' && HEX.test(s[k]))) push(w + '.style.' + k + ' : couleur #RRGGBB ou null attendue.'); });
    if (typeof s.bold !== 'boolean') push(w + '.style.bold : booléen attendu.');
    if (s.fill === null && s.color === null && s.bold !== true) push(w + '.style : au moins une propriété (fond, texte ou gras) attendue.');
  }
  var KEYS = {
    sign: ['columnKey', 'positive', 'negative', 'bold'],
    bars: ['columnKey', 'positive', 'negative'],
    permanent: ['match', 'rowKey', 'seriesId', 'text', 'refColumnKey', 'position', 'scope', 'columnKey', 'style'],
    threshold: ['columnKey', 'op', 'a', 'b', 'unit', 'scope', 'style'],
    rank: ['columnKey', 'dir', 'n', 'ties', 'scope', 'style'],
    heat: ['columnKey', 'three', 'low', 'mid', 'high']
  };
  /** Liste des erreurs (vide = valide). Clés de ligne / colonne inconnues TOLÉRÉES (supprimées depuis : règle inerte). */
  function validateRules(list, where, push) {
    if (list === undefined || list === null) return;
    if (!Array.isArray(list) || list.length > MAX_RULES) { push(where + ' : liste de ' + MAX_RULES + ' règles au plus attendue.'); return; }
    var ids = Object.create(null);   // V146 (D7) : registre sans prototype (« constructor », « __proto__ »… sont des identifiants comme les autres)
    list.forEach(function (r, i) {
      var w = where + '[' + i + ']';
      if (!obj(r) || TYPES.indexOf(r.type) === -1) { push(w + ' : type de règle inconnu.'); return; }
      var allowed = ['id', 'type', 'enabled'].concat(KEYS[r.type]);
      Object.keys(r).forEach(function (k) { if (allowed.indexOf(k) === -1) push(w + ' : clé inconnue « ' + k + ' ».'); });
      if (typeof r.id !== 'string' || !RULE_ID.test(r.id)) push(w + '.id : identifiant [A-Za-z0-9_-]{1,64} attendu.');
      else if (ids[r.id]) push(w + '.id : identifiant en double (' + r.id + ').');
      else ids[r.id] = true;
      if (typeof r.enabled !== 'boolean') push(w + '.enabled : booléen attendu.');
      if (!keyOrNull(r.columnKey)) push(w + '.columnKey : columnKey ou null attendu.');
      var color = function (k) { if (!(typeof r[k] === 'string' && HEX.test(r[k]))) push(w + '.' + k + ' : couleur #RRGGBB attendue.'); };
      if (r.type === 'sign' || r.type === 'bars') { color('positive'); color('negative'); }
      if (r.type === 'sign' && typeof r.bold !== 'boolean') push(w + '.bold : booléen attendu.');
      if (r.type === 'heat') { color('low'); color('mid'); color('high'); if (typeof r.three !== 'boolean') push(w + '.three : booléen attendu.'); }
      if (r.type === 'permanent' || r.type === 'threshold' || r.type === 'rank') {
        if (SCOPES.indexOf(r.scope) === -1) push(w + '.scope : cell ou row attendu.');
        validateStyle(r.style, w, push);
      }
      if (r.type === 'permanent') {
        if (MATCHES.indexOf(r.match) === -1) { push(w + '.match : row, series, text ou position attendu.'); return; }
        if (r.match === 'row' && !keyOrNull(r.rowKey)) push(w + '.rowKey : rowKey ou null attendu.');
        if (r.match === 'series' && !(typeof r.seriesId === 'string' && r.seriesId && chars(r.seriesId) <= 200)) push(w + '.seriesId : identifiant de série attendu.');
        if (r.match === 'text' && !(typeof r.text === 'string' && r.text.length > 0 && chars(r.text) <= MAX_TEXT)) push(w + '.text : texte exact de 1 à ' + MAX_TEXT + ' caractères attendu.');
        if (r.match === 'position' && !(Number.isInteger(r.position) && r.position >= 1 && r.position <= MAX_POSITION)) push(w + '.position : entier de 1 à ' + MAX_POSITION + ' attendu (1 = première ligne de données, hors en-têtes).');
        if ((r.match === 'series' || r.match === 'text') && !keyOrNull(r.refColumnKey)) push(w + '.refColumnKey : columnKey ou null attendu.');
        ['rowKey', 'seriesId', 'text', 'refColumnKey', 'position'].forEach(function (k) {
          var need = { rowKey: r.match === 'row', seriesId: r.match === 'series', text: r.match === 'text', refColumnKey: r.match === 'series' || r.match === 'text', position: r.match === 'position' }[k];
          if (!need && has(r, k)) push(w + '.' + k + ' : sans objet pour match = ' + r.match + '.');
          if (need && !has(r, k)) push(w + '.' + k + ' : obligatoire pour match = ' + r.match + '.');
        });
      }
      if (r.type === 'threshold') {
        if (OPS.indexOf(r.op) === -1) push(w + '.op : opérateur inconnu.');
        if (!finite(r.a)) push(w + '.a : seuil numérique fini attendu.');
        if (r.op === 'between') { if (!finite(r.b) || (finite(r.a) && r.b < r.a)) push(w + '.b : borne haute finie ≥ seuil bas attendue.'); }
        else if (r.b !== null) push(w + '.b : null attendu hors intervalle.');
        if (r.unit !== 'pct' && r.unit !== 'plain') push(w + '.unit : pct ou plain attendu.');
      }
      if (r.type === 'rank') {
        if (r.dir !== 'top' && r.dir !== 'bottom') push(w + '.dir : top ou bottom attendu.');
        if (!(typeof r.n === 'number' && Math.floor(r.n) === r.n && r.n >= 1 && r.n <= MAX_N)) push(w + '.n : entier de 1 à ' + MAX_N + ' attendu.');
        if (typeof r.ties !== 'boolean') push(w + '.ties : booléen attendu.');
      }
    });
  }
  function validate(list) { var errs = []; validateRules(list, 'style.conditionalRules', function (m) { errs.push(m); }); return errs; }

  /* --- résolution --------------------------------------------------------------------------------------- */
  function rulesOf(el) { return obj(el) && obj(el.style) && Array.isArray(el.style.conditionalRules) ? el.style.conditionalRules : []; }
  /** P11-37 D9 : règles liées à une IDENTITÉ financière, jamais à une position : mise en évidence permanente d'UNE ligne désignée
      par son rowKey (match « row », qui suit le libellé dans une liaison Excel par libellé) ou d'une série (match « series »).
      Les règles par valeur (signe, barres, seuils, classement, échelle) et par texte s'appliquent à ce que contiennent les cellules :
      elles ne dépendent pas du mode d'identification des lignes et n'en font pas partie. Source unique du garde
      excel-automation.js › identityBoundRules. */
  function identityRule(r) { return obj(r) && r.type === 'permanent' && (r.match === 'row' ? typeof r.rowKey === 'string' && r.rowKey.length > 0 : r.match === 'series'); }
  function identityBound(el) { return rulesOf(el).filter(identityRule); }
  function dataRows(el) {
    var head = obj(el.content.sort) && Array.isArray(el.content.sort.headerRows) ? el.content.sort.headerRows : [];
    return el.content.rows.filter(function (r) { return head.indexOf(r.rowKey) === -1; });
  }
  function colExists(el, ck) { return typeof ck === 'string' && el.content.columns.some(function (c) { return c.columnKey === ck; }); }
  /** Statistiques d'une colonne (valeurs valides des lignes de données). */
  function stats(el, ck) {
    var vals = [];
    var fams = Object.create(null);
    dataRows(el).forEach(function (r) { var n = numeric(el, r, ck); if (n) { vals.push({ rowKey: r.rowKey, v: n.v }); fams[n.fam] = true; } });
    // V144 (D3) : familles d'unités présentes ; plus d'une = valeurs non comparables (règles statistiques suspendues)
    var s = { vals: vals, min: 0, max: 0, abs: 0, pos: false, neg: false, mixedUnits: Object.keys(fams).length > 1 };
    vals.forEach(function (x, i) {
      if (!i || x.v < s.min) s.min = x.v;
      if (!i || x.v > s.max) s.max = x.v;
      if (Math.abs(x.v) > s.abs) s.abs = Math.abs(x.v);
      if (x.v > 0) s.pos = true;
      if (x.v < 0) s.neg = true;
    });
    return s;
  }
  /** Géométrie d'une barre en % de la largeur de la cellule : { left, width } ou null (zéro, M = 0, non numérique). */
  function barGeometry(v, s) {
    if (!finite(v) || v === 0 || !(s.abs > 0)) return null;
    var mix = s.pos && s.neg, w = Math.abs(v) / s.abs * (mix ? 50 : 100);
    return { left: v < 0 ? (mix ? 50 - w : 100 - w) : (mix ? 50 : 0), width: w };
  }
  /** V146 (D6) : (x - lo) / (hi - lo) sans débordement intermédiaire : si hi - lo dépasse les doubles, rapport des moitiés
      (division par 2 exacte, résultat identique au calcul direct). Écart nul : x - lo (convention V142 « || 1 »). */
  function ratio(x, lo, hi) {
    var d = hi - lo;
    if (d === 0) return x - lo;
    return isFinite(d) ? (x - lo) / d : (x / 2 - lo / 2) / (hi / 2 - lo / 2);
  }
  function heatColor(v, s, r) {
    if (!s.vals.length) return null;
    if (s.min === s.max) return (r.three ? r.mid : r.low).toUpperCase();
    if (!r.three) return hexMix(r.low, r.high, ratio(v, s.min, s.max));
    var c = s.min < 0 && s.max > 0 ? 0 : isFinite(s.min + s.max) ? (s.min + s.max) / 2 : s.min / 2 + s.max / 2;   // V146 (D6)
    return v <= c ? hexMix(r.low, r.mid, ratio(v, s.min, c)) : hexMix(r.mid, r.high, ratio(v, c, s.max));
  }
  function codeCompare(a, b) { return a < b ? -1 : a > b ? 1 : 0; }   // départage déterministe (rowKey), indépendant de l'ordre visuel
  function rankSet(el, r) {
    var s = stats(el, r.columnKey), list = s.vals.slice().sort(function (x, y) {
      return (r.dir === 'top' ? y.v - x.v : x.v - y.v) || codeCompare(x.rowKey, y.rowKey);
    });
    var chosen = list.slice(0, r.n), set = Object.create(null);
    if (r.ties && chosen.length && list.length > chosen.length) {
      var edge = chosen[chosen.length - 1].v;
      list.forEach(function (x, i) { if (i < chosen.length || x.v === edge) set[x.rowKey] = true; });
    } else chosen.forEach(function (x) { set[x.rowKey] = true; });
    return set;
  }
  function textOf(cell) { return obj(cell) && typeof cell.value === 'string' ? cell.value : null; }
  function seriesOf(el, cell) {
    if (!obj(cell) || typeof cell.bindingId !== 'string') return null;
    var b = (el.bindings || []).filter(function (x) { return obj(x) && x.bindingId === cell.bindingId; })[0];
    return b && typeof b.seriesId === 'string' && b.seriesId ? b.seriesId : null;
  }
  /** Lignes visées par une mise en évidence permanente : { rows: {rowKey: true}, status }. */
  function permanentRows(el, r) {
    var rows = Object.create(null), n = 0;
    if (r.match === 'row') {
      if (r.rowKey && el.content.rows.some(function (x) { return x.rowKey === r.rowKey; })) { rows[r.rowKey] = true; return { rows: rows, status: 'ok' }; }
      return { rows: rows, status: 'missing-row' };
    }
    if (r.match === 'position') {   // P12-19 : suit la POSITION courante (après tri, insertion, suppression…), jamais la donnée
      var data = dataRows(el);
      if (Number.isInteger(r.position) && r.position >= 1 && r.position <= data.length) { rows[data[r.position - 1].rowKey] = true; return { rows: rows, status: 'ok' }; }
      return { rows: rows, status: 'missing-row' };   // position momentanément inexistante : règle conservée, inactive
    }
    if (!colExists(el, r.refColumnKey)) return { rows: rows, status: 'missing-column' };
    el.content.rows.forEach(function (x) {
      var cell = obj(x.cells) ? x.cells[r.refColumnKey] : null;
      var hit = r.match === 'text' ? textOf(cell) === r.text : seriesOf(el, cell) === r.seriesId;
      if (hit) { rows[x.rowKey] = true; n++; }
    });
    if (!n) return { rows: rows, status: 'missing-row' };
    if (r.match === 'series' && n > 1) return { rows: {}, status: 'ambiguous' };   // identifiant censé unique : jamais appliqué au hasard
    return { rows: rows, status: 'ok' };
  }

  /**
   * Styles conditionnels effectifs d'un tableau : { cells: {rowKey: {columnKey: {fill?, color?, bold?, bar?, zero?}}},
   * status: {ruleId: 'ok'|'disabled'|'missing-column'|'missing-row'|'ambiguous'} }. Statistiques calculées une fois par
   * règle (jamais par cellule). Aucune mutation de l'élément.
   */
  function resolve(el) {
    var out = { cells: Object.create(null), status: Object.create(null) }, rules = rulesOf(el);   // V146 (D7) : clés arbitraires
    if (!rules.length || !obj(el.content) || !Array.isArray(el.content.rows) || !Array.isArray(el.content.columns)) return out;
    var data = dataRows(el), cols = el.content.columns.map(function (c) { return c.columnKey; });
    // P12-19 : une règle de POSITION l'emporte, propriété par propriété, sur ce qu'une mise en évidence permanente par donnée,
    // nom ou série a RÉELLEMENT posé ; face aux autres familles de règles, l'ordre de la liste reste seul juge.
    var from = '', named = Object.create(null);   // from : origine de la règle en cours ; named : valeurs posées par donnée / nom / série
    function put(rk, ck, prop, v) {
      var row = out.cells[rk] || (out.cells[rk] = Object.create(null)), c = row[ck] || (row[ck] = {});
      var key = JSON.stringify([rk, ck, prop]);
      if (c[prop] === undefined || (from === 'position' && named[key])) { c[prop] = v; named[key] = from === 'named'; }
    }
    function applyStyle(rk, ck, s) {
      if (s.fill) put(rk, ck, 'fill', s.fill.toUpperCase());
      if (s.color) put(rk, ck, 'color', s.color.toUpperCase());
      if (s.bold) put(rk, ck, 'bold', true);
    }
    function targets(rk, r) { return r.scope === 'row' ? cols : [r.columnKey]; }
    rules.forEach(function (r) {
      if (!obj(r)) return;
      from = r.type !== 'permanent' ? '' : r.match === 'position' ? 'position' : 'named';
      if (!r.enabled) { out.status[r.id] = 'disabled'; return; }
      if (r.type === 'permanent') {
        if (r.scope === 'cell' && !colExists(el, r.columnKey)) { out.status[r.id] = 'missing-column'; return; }
        var p = permanentRows(el, r);
        out.status[r.id] = p.status;
        el.content.rows.forEach(function (x) { if (p.rows[x.rowKey]) targets(x.rowKey, r).forEach(function (ck) { applyStyle(x.rowKey, ck, r.style); }); });
        return;
      }
      if (!colExists(el, r.columnKey)) { out.status[r.id] = 'missing-column'; return; }
      var ck = r.columnKey;
      // V144 (D3) : barres, classement, échelle comparent les valeurs entre elles : unités incompatibles = règle suspendue,
      // conservée, réactivée dès que les données redeviennent compatibles (jamais de conversion, jamais de devise inventée)
      if ((r.type === 'bars' || r.type === 'rank' || r.type === 'heat') && stats(el, ck).mixedUnits) { out.status[r.id] = 'incompatible-units'; return; }
      out.status[r.id] = 'ok';
      if (r.type === 'sign') {
        data.forEach(function (x) {
          var n = numeric(el, x, ck);
          if (!n || n.v === 0) return;
          put(x.rowKey, ck, 'color', (n.v > 0 ? r.positive : r.negative).toUpperCase());
          if (r.bold) put(x.rowKey, ck, 'bold', true);
        });
      } else if (r.type === 'bars') {
        var s = stats(el, ck), mix = s.pos && s.neg && s.abs > 0;
        data.forEach(function (x) {
          var n = numeric(el, x, ck);
          if (!n) return;
          var g = barGeometry(n.v, s);
          if (g) put(x.rowKey, ck, 'bar', { left: g.left, width: g.width, color: (n.v > 0 ? r.positive : r.negative).toUpperCase(), zero: mix ? 50 : null });
          else if (mix) put(x.rowKey, ck, 'bar', { left: 50, width: 0, color: null, zero: 50 });   // zéro : ligne du zéro seule
        });
      } else if (r.type === 'threshold') {
        data.forEach(function (x) {
          var n = numeric(el, x, ck);
          if (n && n.scale === r.unit && compare(n.v, r)) targets(x.rowKey, r).forEach(function (c) { applyStyle(x.rowKey, c, r.style); });
        });
      } else if (r.type === 'rank') {
        var set = rankSet(el, r);
        data.forEach(function (x) { if (set[x.rowKey]) targets(x.rowKey, r).forEach(function (c) { applyStyle(x.rowKey, c, r.style); }); });
      } else if (r.type === 'heat') {
        var hs = stats(el, ck);
        data.forEach(function (x) {
          var n = numeric(el, x, ck), c = n ? heatColor(n.v, hs, r) : null;
          if (c) put(x.rowKey, ck, 'fill', c);
        });
      }
    });
    return out;
  }

  /* --- cycle de vie -------------------------------------------------------------------------------------- */
  /**
   * Clés de ligne / colonne SUPPRIMÉES (before → draft) : les règles qui les visent deviennent inertes (clé → null) AVANT
   * qu'une clé libérée puisse être réutilisée par table-structure.js › fresh : une règle n'est jamais transférée à une
   * autre ligne ou colonne. Appelé par workspace.js › commit (toutes les mutations du client) ; aucune autre modification.
   */
  function orphanDeleted(before, draft) {
    var prev = Object.create(null);
    (before.slides || []).forEach(function (s) { (s.elements || []).forEach(function (e) { if (e.kind === 'table') prev[e.elementId] = e; }); });
    (draft.slides || []).forEach(function (s) {
      (s.elements || []).forEach(function (e) {
        var old = prev[e.elementId], rules = rulesOf(e);
        if (!rules.length || e.kind !== 'table') return;
        // V144 (§ 9) : une clé n'est valide que si elle existe AVANT et APRÈS la transaction (tableau existant), ou dans le
        // tableau lui-même s'il est NOUVEAU (collage d'une plage, copie…) : une clé absente (ligne hors plage copiée,
        // supprimée, ou déjà orpheline) passe à null tout de suite, avant toute réutilisation par table-structure › fresh.
        var rows = Object.create(null), cols = Object.create(null), base = old || e;
        e.content.rows.forEach(function (r) { rows[r.rowKey] = true; });
        e.content.columns.forEach(function (c) { cols[c.columnKey] = true; });
        var okR = Object.create(null), okC = Object.create(null);
        base.content.rows.forEach(function (r) { if (rows[r.rowKey]) okR[r.rowKey] = true; });
        base.content.columns.forEach(function (c) { if (cols[c.columnKey]) okC[c.columnKey] = true; });
        rules.forEach(function (r) {
          if (!obj(r)) return;
          if (typeof r.columnKey === 'string' && !okC[r.columnKey]) r.columnKey = null;
          if (typeof r.refColumnKey === 'string' && !okC[r.refColumnKey]) r.refColumnKey = null;
          if (r.type === 'permanent' && r.match === 'row' && typeof r.rowKey === 'string' && !okR[r.rowKey]) r.rowKey = null;
        });
      });
    });
  }
  function nextId(rules) {
    var n = 1;
    while (rules.some(function (r) { return r && r.id === 'cf' + n; })) n++;
    return 'cf' + n;
  }
  /** Unité du seuil d'une colonne : 'pct' si ses valeurs sont des pourcentages (ou points de base), sinon 'plain'. */
  function columnUnit(el, ck) {
    var pct = 0, plain = 0;
    dataRows(el).forEach(function (r) { var n = numeric(el, r, ck); if (n) { if (n.scale === 'pct') pct++; else plain++; } });
    if (!pct && !plain) {
      var f = cellFormat(el, null, ck);
      return f.kind === 'percent' || f.kind === 'bps' ? 'pct' : 'plain';
    }
    return pct >= plain ? 'pct' : 'plain';
  }

  DM.conditionalFormat = Object.freeze({
    TYPES: TYPES, OPS: OPS, MAX_RULES: MAX_RULES, MAX_N: MAX_N, MAX_POSITION: MAX_POSITION,
    resolve: resolve, validate: validate, validateRules: validateRules, orphanDeleted: orphanDeleted,
    numeric: numeric, normalize: normalize, family: family, stats: stats, barGeometry: barGeometry, heatColor: heatColor, compare: compare, hexMix: hexMix,
    permanentRows: permanentRows, nextId: nextId, columnUnit: columnUnit, rulesOf: rulesOf, seriesOf: seriesOf, clone: clone,
    identityRule: identityRule, identityBound: identityBound
  });
})(window.DeckMaker = window.DeckMaker || {});
