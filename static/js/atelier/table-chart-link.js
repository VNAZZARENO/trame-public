/* ==========================================================================
   TRAME — P12-12 : GRAPHIQUE RELIÉ À UN TABLEAU (moteur PUR : ni DOM, ni réseau, ni second moteur financier)
   Référence : 12 - PHASE 12.md (BUG FEATURES N°12) + POC V2 « 30 - TRAME_POC_P12-12_GRAPHIQUE_DEPUIS_TABLEAU_V2.html ».
   Conventions : docs/rapport_programmation/PHASE12_P12-12_CONVENTIONS_ET_PLAN.md (à valider).
   - Clé additive facultative element.tableLink (absente = graphique inchangé). Adressage par IDENTITÉS (rowKey, columnKey,
     elementId), jamais par adresse A1 ni position : tris, déplacements et insertions ne changent jamais la source.
   - Valeurs = cell.value réelle (résultat de formule compris), jamais le texte mis en forme. Cellule vide, texte, booléen,
     formule en erreur ou périmée : point ABSENT (null), jamais 0, jamais la dernière valeur calculée.
   - Aucune conversion d'unité : pourcentages, devises, points de base lus bruts ; unités différentes = avertissement.
   - Source supprimée ou graphique indisponible : AUCUNE ancienne valeur n'est conservée ni exportée (points retirés ou
     null), identités et styles gardés, état visible ; jamais repointé. La source redevenue valide réactualise le graphique.
   - Rendu, miniatures, exports PDF/PPTX lisent content.series[].cachedPoints : ce module les MATÉRIALISE, il ne les remplace pas.
   ========================================================================== */
(function (DM) {
  'use strict';
  var HEADER_KEY = '@header';
  var VERSION = 1;
  var ORIENTATIONS = ['columns', 'rows'];
  var LINEAR_TYPES = ['line', 'column', 'bar', 'area'];
  var KEY_RE = /^[A-Za-z0-9_-]{1,64}$/;
  var KEY = { test: function (v) { return typeof v === 'string' && KEY_RE.test(v); } };   // jamais de coercition (parité Python)
  var LABEL_MAX = 120;
  var ISO = /^\d{4}-\d{2}-\d{2}$/;
  var MAX_NUM = 1e100;

  function isObj(v) { return !!v && typeof v === 'object' && !Array.isArray(v); }
  function clone(v) { return JSON.parse(JSON.stringify(v)); }
  function num(v) { return typeof v === 'number' && isFinite(v) && Math.abs(v) <= MAX_NUM ? v : null; }
  function validIsoDay(s) {
    if (typeof s !== 'string' || !ISO.test(s)) return false;
    var t = Date.parse(s + 'T00:00:00Z');
    return isFinite(t) && new Date(t).toISOString().slice(0, 10) === s;
  }

  /* --- lecture du tableau (ordre d'affichage = ordre des lignes du contenu, tri déjà appliqué) ---------------------- */
  function grid(table) {
    var c = table.content, showHeader = !(table.style && table.style.showHeader === false);
    var rows = [], i;
    if (showHeader) {
      var hc = {};
      c.columns.forEach(function (col) { hc[col.columnKey] = { value: col.header === undefined ? null : col.header, header: true }; });
      rows.push({ key: HEADER_KEY, cells: hc });
    }
    for (i = 0; i < c.rows.length; i++) rows.push({ key: c.rows[i].rowKey, cells: c.rows[i].cells || {} });
    return { rows: rows, cols: c.columns.map(function (x) { return x.columnKey; }), showHeader: showHeader };
  }
  function cellFormat(table, rowKey, colKey) {
    var st = table.style || {}, own = ((st.cellStyles || {})[rowKey] || {})[colKey];
    if (own && own.format) return own.format;
    var col = (st.columnStyles || {})[colKey];
    return (col && col.format) || null;
  }
  function unitOf(f) {
    if (!f) return 'number';
    if (f.kind === 'percent') return 'percent' + (f.percentBasis ? ':' + f.percentBasis : '');
    if (f.kind === 'currency') return 'currency:' + (f.currency || '');
    return f.kind || 'number';
  }
  /** Valeur numérique d'une cellule (ou null) et motif d'absence : 'empty' | 'text' | 'formula'. */
  function readCell(cell) {
    if (!cell) return { v: null, why: 'empty' };
    if (cell.formula && cell.formula.state !== 'valid') return { v: null, why: 'formula' };
    var v = cell.value;
    if (v === null || v === undefined || v === '') return { v: null, why: 'empty' };
    var n = num(v);
    return n === null ? { v: null, why: 'text' } : { v: n, why: null };
  }
  /** Cellule à formule en erreur ou périmée : jamais utilisée (valeur, abscisse ou nom). */
  function stale(cell) { return !!(cell && cell.formula && cell.formula.state !== 'valid'); }
  function labelText(v) {
    if (v === null || v === undefined) return '';
    if (typeof v === 'number') return String(v).replace('.', ',');
    return String(v).trim();
  }

  /* --- validation du lien (miroir Python : trame/table_chart_link.py) ---------------------------------------------- */
  function validateLink(l, push) {
    var ok = true;
    function bad(m) { ok = false; push('tableLink : ' + m); }
    if (!isObj(l)) { bad('objet attendu.'); return false; }
    var allowed = ['version', 'tableElementId', 'cells', 'orientation', 'headers', 'headerKey', 'axisKey', 'seriesOff', 'names', 'kinds', 'keys', 'status', 'labels', 'autoKinds', 'autoFormat'];
    Object.keys(l).forEach(function (k) { if (allowed.indexOf(k) === -1) bad('clé inconnue « ' + k + ' ».'); });
    if (l.version !== VERSION) bad('version ' + VERSION + ' attendue.');
    if (typeof l.tableElementId !== 'string' || !l.tableElementId) bad('tableElementId attendu.');
    if (ORIENTATIONS.indexOf(l.orientation) === -1) bad('orientation columns ou rows attendue.');
    if (typeof l.headers !== 'boolean') bad('headers booléen attendu.');
    if (!(l.headerKey === null || (typeof l.headerKey === 'string' && (l.headerKey === HEADER_KEY || KEY.test(l.headerKey))))) bad('headerKey invalide.');
    if (!(l.axisKey === null || (typeof l.axisKey === 'string' && (l.axisKey === HEADER_KEY || KEY.test(l.axisKey))))) bad('axisKey invalide.');
    if (!isObj(l.cells) || !Object.keys(l.cells).length) bad('cells : au moins une cellule attendue.');
    else Object.keys(l.cells).forEach(function (r) {
      if (!(r === HEADER_KEY || KEY.test(r)) || !Array.isArray(l.cells[r]) || !l.cells[r].length || l.cells[r].some(function (c) { return !KEY.test(c); })) bad('cells : rowKey → liste de columnKey attendu.');
      else if (new Set(l.cells[r]).size !== l.cells[r].length) bad('cells : columnKey en double.');
    });
    if (!Array.isArray(l.seriesOff) || l.seriesOff.some(function (k) { return typeof k !== 'string'; }) || new Set(l.seriesOff).size !== l.seriesOff.length) bad('seriesOff : liste sans doublon attendue.');
    if (!isObj(l.names) || Object.keys(l.names).some(function (k) { return typeof l.names[k] !== 'string' || l.names[k].length > 120; })) bad('names : textes de 120 caractères au plus attendus.');
    if (!isObj(l.kinds) || Object.keys(l.kinds).some(function (k) { return ['column', 'line', 'area'].indexOf(l.kinds[k]) === -1; })) bad('kinds : column, line ou area attendu.');
    if (!isObj(l.keys) || Object.keys(l.keys).some(function (k) { return typeof l.keys[k] !== 'string' || !/^[sp][0-9]+$/.test(l.keys[k]); })) bad('keys : identités de séries (s1, s2…) attendues.');
    else if (new Set(Object.keys(l.keys).map(function (k) { return l.keys[k]; })).size !== Object.keys(l.keys).length) bad('keys : identités de séries en double.');
    ['labels', 'autoKinds', 'autoFormat'].forEach(function (n) { if (l[n] !== undefined && !isObj(l[n])) bad(n + ' : objet attendu.'); });
    return ok;
  }
  function defaultLink(tableElementId, cells, opts) {
    var o = opts || {};
    return { version: VERSION, tableElementId: tableElementId, cells: cells, orientation: o.orientation || 'columns',
      headers: o.headers !== false, headerKey: o.headerKey === undefined ? null : o.headerKey, axisKey: o.axisKey === undefined ? null : o.axisKey,
      seriesOff: o.seriesOff || [], names: o.names || {}, kinds: o.kinds || {}, keys: o.keys || {} };
  }

  /* --- analyse : lien + tableau → modèle de graphique (logique du POC V2, mais par identités) ------------------------ */
  function analyse(link, table, type, xKind) {
    var g = grid(table), warnings = [], missing = { dims: [], obs: [] };
    var rowIdx = {}, colIdx = {};
    g.rows.forEach(function (r, i) { rowIdx[r.key] = i; });
    g.cols.forEach(function (c, i) { colIdx[c] = i; });
    var byCols = link.orientation === 'columns';
    // cellules sélectionnées encore présentes ; les références disparues sont signalées, jamais réaffectées
    var has = {}, rsSet = {}, csSet = {};
    Object.keys(link.cells).forEach(function (rk) {
      link.cells[rk].forEach(function (ck) {
        if (rowIdx[rk] === undefined) { if (missing.obs.indexOf(byCols ? rk : ck) === -1 && byCols) missing.obs.push(rk); if (!byCols && missing.dims.indexOf(rk) === -1) missing.dims.push(rk); return; }
        if (colIdx[ck] === undefined) { if (byCols) { if (missing.dims.indexOf(ck) === -1) missing.dims.push(ck); } else if (missing.obs.indexOf(ck) === -1) missing.obs.push(ck); return; }
        has[rk + '\u0001' + ck] = true; rsSet[rk] = true; csSet[ck] = true;
      });
    });
    var rs = g.rows.map(function (r) { return r.key; }).filter(function (k) { return rsSet[k]; });
    var cs = g.cols.filter(function (k) { return csSet[k]; });
    var dim = byCols ? cs : rs, obs = byCols ? rs : cs;
    if (!byCols) dim = dim.filter(function (k) { return k !== HEADER_KEY; });   // la ligne d'en-têtes n'est jamais une série
    function sel(d, o) { return byCols ? !!has[o + '\u0001' + d] : !!has[d + '\u0001' + o]; }
    function cellAt(d, o) {
      var rk = byCols ? o : d, ck = byCols ? d : o, row = g.rows[rowIdx[rk]];
      return { cell: row && row.cells[ck], rk: rk, ck: ck };
    }
    var model = { error: '', warnings: warnings, missing: missing, mode: type === 'scatter' ? 'number' : xKind, series: [], x: [], obs: [], dim: [], head: null, issues: [] };
    var head = null;
    if (link.headers) {
      // en-têtes : la ligne/colonne choisie ; seule l'absence de choix (null) retient la première. Un choix disparu = pas d'en-têtes
      // (jamais une autre ligne prise silencieusement pour noms de séries) + avertissement
      if (link.headerKey === null) head = obs[0] === undefined ? null : obs[0];
      else if (obs.indexOf(link.headerKey) !== -1) head = link.headerKey;
      else { head = null; warnings.push('La ligne ou colonne d\'en-têtes choisie n\'existe plus : noms de séries automatiques (Série 1, 2…).'); model.issues.push({ code: 'header-missing', key: link.headerKey }); }
      if (!byCols && head === HEADER_KEY) head = null;
      obs = obs.filter(function (k) { return k !== head; });
    }
    if (!byCols) obs = obs.filter(function (k) { return true; });
    var axis = link.axisKey, axisOk = axis === null || dim.indexOf(axis) !== -1 || (byCols ? colIdx[axis] !== undefined : rowIdx[axis] !== undefined);
    var axisInSel = axis !== null && dim.indexOf(axis) !== -1;
    model.obs = obs; model.dim = dim; model.head = head;
    var off = link.seriesOff || [];
    var data = dim.filter(function (d) { return d !== axis && obs.some(function (o) { return sel(d, o); }); });
    var nth = 0;
    data.forEach(function (d) {
      nth += 1;
      var key = link.keys && link.keys[d] || null;
      var hc = head !== null && sel(d, head) ? cellAt(d, head).cell : null;
      var hdr = hc && !stale(hc) ? labelText(hc.value).slice(0, LABEL_MAX) : '';
      var name = link.names && link.names[d] !== undefined ? link.names[d] : (hdr || 'Série ' + nth);
      var vals = [], units = {}, absent = { empty: 0, text: 0, formula: 0 };
      obs.forEach(function (o) {
        if (!sel(d, o)) { vals.push(null); absent.empty += 1; return; }
        var at = cellAt(d, o), r = readCell(at.cell);
        vals.push(r.v);
        if (r.v === null) absent[r.why] += 1; else units[unitOf(cellFormat(table, at.rk, at.ck))] = true;
      });
      model.series.push({ dim: d, key: key, name: name, kind: (link.kinds && link.kinds[d]) || (nth === 1 ? 'column' : 'line'), on: off.indexOf(d) === -1,
        values: vals, units: Object.keys(units), absent: absent });
    });
    // abscisses
    var mode = model.mode;
    if (axis !== null && axisOk && !axisInSel) { model.error = 'La colonne ou ligne des abscisses n\'est pas dans la sélection.'; }
    model.x = obs.map(function (o, i) {
      if (axis === null) return mode === 'number' ? i + 1 : String(i + 1);
      if (!axisInSel || !sel(axis, o)) return null;
      var v = cellAt(axis, o).cell, raw = v && v.value;
      if (stale(v)) { model.staleX = (model.staleX || 0) + 1; return null; }
      if (mode === 'number') return num(raw);
      if (mode === 'date') return validIsoDay(raw) ? raw : null;
      var t = labelText(raw); return t === '' ? null : t;
    });
    var active = model.series.filter(function (s) { return s.on; });
    var pie = type === 'pie' || type === 'doughnut';
    if (!model.error) {
      if (!obs.length || !active.length) model.error = 'Sélectionnez des valeurs et au moins une série.';
      else if (model.staleX) model.error = model.staleX + ' abscisse(s) en erreur de formule ou périmée(s) : graphique indisponible.';
      else if (model.x.some(function (v) { return v === null; })) {
        model.error = mode === 'number' ? 'Le nuage XY nécessite des abscisses numériques.' : mode === 'date' ? 'Les dates doivent être au format AAAA-MM-JJ.' : 'Certaines abscisses ne sont pas sélectionnées ou sont vides.';
      } else if (!active.some(function (s) { return s.values.some(function (v) { return v !== null; }); })) model.error = 'Aucune valeur numérique exploitable dans les séries.';
      else if (pie && (active.length !== 1 || active[0].values.some(function (v) { return v === null || v < 0; }) || active[0].values.reduce(function (p, v) { return p + v; }, 0) <= 0)) {
        model.error = 'Sélectionnez une seule série de valeurs positives ou nulles pour ce graphique.';
      } else if (['column', 'bar'].indexOf(type) !== -1 && mode === 'number') model.error = 'Les colonnes et barres utilisent un axe catégoriel ou de dates.';
    }
    // avertissements non bloquants (jamais de remplacement silencieux)
    var tot = { empty: 0, text: 0, formula: 0 };
    active.forEach(function (s) { Object.keys(tot).forEach(function (k) { tot[k] += s.absent[k]; }); });
    if (tot.formula) { warnings.push(tot.formula + ' point(s) en erreur de formule ou périmés : non tracés.'); model.issues.push({ code: 'formula', count: tot.formula }); }
    if (tot.text) warnings.push(tot.text + ' point(s) non numériques (texte) : non tracés.');
    if (tot.empty) warnings.push(tot.empty + ' cellule(s) vide(s) : non tracées, jamais remplacées par zéro.');
    var allUnits = {};
    active.forEach(function (s) { s.units.forEach(function (u) { allUnits[u] = true; }); });
    if (Object.keys(allUnits).length > 1) { warnings.push('Unités différentes entre séries (' + Object.keys(allUnits).join(', ') + ') : aucune conversion appliquée.'); model.issues.push({ code: 'units', units: Object.keys(allUnits) }); }
    if (missing.dims.length) { warnings.push('Source supprimée pour ' + missing.dims.length + ' série(s) : liaison rompue, aucune valeur affichée.'); model.issues.push({ code: 'source-deleted', keys: missing.dims.slice() }); }
    if (missing.obs.length) { warnings.push(missing.obs.length + ' point(s) de la sélection n\'existent plus dans le tableau et sont retirés.'); model.issues.push({ code: 'points-deleted', keys: missing.obs.slice() }); }
    model.units = Object.keys(allUnits);
    return model;
  }

  /* --- matérialisation dans un graphique (cachedPoints), identités de séries stables ------------------------------- */
  function nextKey(link, prefix, reserved) {
    var used = Object.keys(link.keys).map(function (k) { return link.keys[k]; }).concat(reserved || []), n = 1;
    while (used.indexOf(prefix + n) !== -1) n += 1;
    return prefix + n;
  }
  function seriesBinding(label) { return { bindingId: DM.utils.createId('binding'), role: 'series', label: label, seriesId: null, universeId: null }; }

  /** C1 : retire toute valeur (jamais d'ancienne valeur présentée comme actuelle) en gardant identités, liaisons et styles. */
  function blank(chart) {
    var c = chart.content;
    (c.series || []).forEach(function (s) { s.cachedPoints = []; });
    (c.slices || []).forEach(function (s) { s.value = null; });
  }
  /** C4 : un nom modifié par les commandes graphiques existantes devient le nom personnalisé du lien (identité stable). */
  function adoptNames(chart, link) {
    link.labels = link.labels || {};
    var dimOf = {};
    Object.keys(link.keys).forEach(function (d) { dimOf[link.keys[d]] = d; });
    link.names = link.names || {}; link.kinds = link.kinds || {};
    (chart.content.series || []).map(function (s) { return [s.seriesKey, s.label]; })
      .concat((chart.content.slices || []).map(function (s) { return [s.sliceKey, s.label]; })).forEach(function (p) {
        var key = p[0], label = p[1], d = dimOf[key];
        if (d === undefined || link.labels[key] === undefined || label === link.labels[key]) return;
        if (label) link.names[d] = String(label).slice(0, LABEL_MAX); else delete link.names[d];
        link.labels[key] = label;
      });
  }
  /** C4 : même règle pour le type par série d'un graphique combiné (le choix fait sur le graphique est repris dans le lien). */
  function adoptKinds(chart, link) {
    link.autoKinds = link.autoKinds || {};
    var styles = chart.style.seriesStyles || {};
    Object.keys(link.keys).forEach(function (d) {
      var key = link.keys[d], st = styles[key];
      if (!st || !Object.prototype.hasOwnProperty.call(link.autoKinds, key)) return;
      var now = st.chartType || null;
      if (now === link.autoKinds[key]) return;
      if (now) link.kinds[d] = now; else delete link.kinds[d];
      link.autoKinds[key] = now;
    });
  }
  function sameFormat(a, b) { return JSON.stringify(a || null) === JSON.stringify(b || null); }
  var NUMBER_FORMAT = { kind: 'number', decimals: 1, currency: null };
  /**
   * C3 : le format AUTOMATIQUE (mémorisé dans link.autoFormat) suit les unités de la source ; un format choisi à la main
   * (différent du dernier automatique) n'est jamais écrasé, seulement signalé s'il contredit l'unité de la source.
   */
  function axisFormats(chart, link, series, issues, warnings) {
    var st = chart.style;
    if (chart.content.chartType === 'pie' || chart.content.chartType === 'doughnut') return;
    link.autoFormat = link.autoFormat || {};
    ['axisY', 'axisY2'].forEach(function (axis) {
      if (!st[axis]) return;
      var units = {};
      series.forEach(function (s) {
        var ss = (st.seriesStyles || {})[s.key] || {};
        if ((ss.axis === 'secondary') === (axis === 'axisY2')) s.units.forEach(function (u) { units[u] = true; });
      });
      units = Object.keys(units);
      if (!units.length) return;
      var found = axisFormatFor(units), want = found || NUMBER_FORMAT, now = st[axis].format, auto = link.autoFormat[axis];
      if (auto && sameFormat(now, auto)) { st[axis].format = clone(want); link.autoFormat[axis] = clone(want); return; }
      var nowKind = (now && now.kind) || 'number';
      var clash = nowKind !== want.kind || (now && now.percentBasis) !== want.percentBasis || (want.kind === 'currency' && now.currency !== want.currency);
      if (clash) {
        warnings.push('Le format de l\'axe, choisi sur le graphique, ne correspond pas à l\'unité du tableau source : vérifiez-le (aucune conversion).');
        issues.push({ code: 'axis-format', axis: axis });
      }
    });
  }

  /**
   * Met à jour `chart.content.series` (et styles manquants) depuis le tableau. Opère sur le graphique PASSÉ (brouillon) ;
   * retourne { changed, model }. Idempotent : un second appel sur un tableau inchangé ne modifie rien.
   */
  function apply(chart, table) {
    var link = chart.tableLink, c = chart.content, st = chart.style;
    var type = c.chartType;
    function snap() { return JSON.stringify([c.series, c.slices, st.seriesStyles, st.sliceStyles, st.axisY, st.axisY2, chart.bindings, link]); }
    var before = snap();
    adoptNames(chart, link);
    adoptKinds(chart, link);
    var m = analyse(link, table, type, c.xKind);
    var status = { state: 'ok', issues: m.issues, warnings: m.warnings, error: m.error || null };
    if (m.error) {
      status.state = 'error'; link.status = status; blank(chart);
      if (m.missing.dims.length) status.state = 'broken';
      return { changed: before !== snap(), model: m };
    }
    if (m.issues.length) status.state = m.issues.some(function (i) { return i.code === 'source-deleted'; }) ? 'broken'
      : m.issues.some(function (i) { return i.code === 'points-deleted' || i.code === 'formula'; }) ? 'warning' : 'info';
    var pie = type === 'pie' || type === 'doughnut';
    var active = m.series.filter(function (s) { return s.on; });
    if (pie) {
      // une série de valeurs → parts ; identité de part = clé d'observation (ligne ou colonne), mémorisée dans link.keys
      var s0 = active[0];
      c.slices = m.obs.map(function (o, i) {
        var sk = link.keys['obs:' + o] || (link.keys['obs:' + o] = nextKey(link, 'p'));
        var old = (c.slices || []).filter(function (x) { return x.sliceKey === sk; })[0];
        var custom = link.names['obs:' + o];
        return { sliceKey: sk, label: custom !== undefined ? custom : String(m.x[i]).slice(0, LABEL_MAX), value: s0.values[i], bindingId: old ? old.bindingId : null };
      });
      st.sliceStyles = st.sliceStyles || {};
      var colors = DM.contracts.CHART_PALETTE;
      c.slices.forEach(function (sl, i) { if (!st.sliceStyles[sl.sliceKey]) st.sliceStyles[sl.sliceKey] = { color: colors[i % colors.length] || DM.contracts.CHART_OTHER_COLOR }; });
      Object.keys(st.sliceStyles).forEach(function (k) { if (!c.slices.some(function (sl) { return sl.sliceKey === k; })) delete st.sliceStyles[k]; });
      c.slices.forEach(function (sl) { if (sl.bindingId === null) { var b = seriesBinding(sl.label); b.role = 'cell'; chart.bindings.push(b); sl.bindingId = b.bindingId; } });
      var liveCells = {};
      c.slices.forEach(function (sl) { liveCells[sl.bindingId] = true; });
      chart.bindings = chart.bindings.filter(function (b) { return b.role !== 'cell' || liveCells[b.bindingId]; });
    } else {
      var broken = (c.series || []).filter(function (s) {   // source supprimée : série rompue, vidée
        return m.missing.dims.some(function (d) { return link.keys[d] === s.seriesKey; });
      });
      var oldByKey = {};
      (c.series || []).forEach(function (s) { oldByKey[s.seriesKey] = s; });
      var scatter = type === 'scatter';
      var next = [];
      active.forEach(function (s) {
        var sk = s.key || (link.keys[s.dim] = nextKey(link, 's', (st.fillZones || []).flatMap(function (z) {
          return [z.seriesA, z.seriesB];
        })));
        if (!s.key) s.key = sk;
        var old = oldByKey[sk], pts = [];
        m.obs.forEach(function (o, i) {
          if (scatter) { if (s.values[i] !== null) pts.push({ x: m.x[i], y: s.values[i] }); } else pts.push({ x: m.x[i], y: s.values[i] });
        });
        var ser = { seriesKey: sk, label: s.name, bindingId: old ? old.bindingId : null, cachedPoints: pts };
        if (scatter) {
          var ox = old && old.xSource;
          ser.xSource = ox || null;
        }
        next.push(ser);
      });
      broken.forEach(function (s) { if (!next.some(function (n) { return n.seriesKey === s.seriesKey; })) { s.cachedPoints = []; next.push(s); } });
      // liaisons : une par série, conservées d'une passe à l'autre ; celles des séries retirées sont supprimées
      var keep = {};
      next.forEach(function (s) {
        if (!s.bindingId) { var b = seriesBinding(s.label); chart.bindings.push(b); s.bindingId = b.bindingId; }
        keep[s.bindingId] = true;
        if (s.xSource === null) {
          var xb = seriesBinding(m.head === null ? 'Abscisses' : 'Série X');
          chart.bindings.push(xb);
          s.xSource = { bindingId: xb.bindingId, label: 'Série X' }; keep[xb.bindingId] = true;
        } else if (s.xSource) keep[s.xSource.bindingId] = true;
      });
      chart.bindings = chart.bindings.filter(function (b) { return keep[b.bindingId] || b.role !== 'series' || !isTableSeriesBinding(chart, b, c, oldByKey); });
      c.series = next;
      st.seriesStyles = st.seriesStyles || {};
      var used = Object.keys(st.seriesStyles).map(function (k) { return String(st.seriesStyles[k].color || '').toUpperCase(); });
      next.forEach(function (s) {
        if (st.seriesStyles[s.seriesKey]) return;
        var color = DM.contracts.CHART_PALETTE.filter(function (x) { return used.indexOf(x.toUpperCase()) === -1; })[0] || DM.contracts.CHART_OTHER_COLOR;
        used.push(color.toUpperCase());
        st.seriesStyles[s.seriesKey] = scatter ? { color: color, lineWidthPt: 2, showMarkers: true, markerSizePt: 6, showLine: false } : { color: color, lineWidthPt: 2, showMarkers: false };
      });
      Object.keys(st.seriesStyles).forEach(function (k) { if (!next.some(function (s) { return s.seriesKey === k; })) delete st.seriesStyles[k]; });
      if (type === 'combo' || c.chartType === 'column' && Object.keys(link.kinds || {}).length) {
        // type par série du graphique combiné : n'écrit que ce que l'utilisateur a choisi dans le lien
        active.forEach(function (s) {
          if (!st.seriesStyles[s.key]) return;
          if (link.kinds && link.kinds[s.dim]) st.seriesStyles[s.key].chartType = link.kinds[s.dim];
          link.autoKinds[s.key] = st.seriesStyles[s.key].chartType || null;
        });
      }
    }
    link.labels = {};
    (c.series || []).forEach(function (s) { link.labels[s.seriesKey] = s.label; });
    (c.slices || []).forEach(function (s) { link.labels[s.sliceKey] = s.label; });
    axisFormats(chart, link, active, status.issues, status.warnings);
    if (status.state === 'ok' && status.issues.length) status.state = 'info';
    link.status = status;
    return { changed: before !== snap(), model: m };
  }
  function isTableSeriesBinding(chart, b) {
    // une liaison « series » sans seriesId, étiquetée par une série du lien, est celle d'une série de tableau ; les liaisons
    // DataLoader (seriesId renseigné) ne sont jamais touchées
    return !b.seriesId;
  }

  /** Format d'axe Y commun : repris seulement si toutes les séries tracées ont la MÊME unité (jamais de conversion). */
  function axisFormatFor(units) {
    if (units.length !== 1) return null;
    var u = units[0];
    if (u === 'percent') return { kind: 'percent', decimals: 1, currency: null };
    if (u === 'percent:fraction') return { kind: 'percent', decimals: 1, currency: null, percentBasis: 'fraction' };
    if (u === 'bps') return { kind: 'bps', decimals: 0, currency: null };
    if (u.indexOf('currency:') === 0 && u.length > 9) return { kind: 'currency', decimals: 2, currency: u.slice(9) };
    return null;
  }
  /** Type d'axe X (catégories / dates / numérique) : adapte le format de l'axe sans toucher aux autres réglages. */
  function setXKind(chart, xKind) {
    var c = chart.content, st = chart.style;
    if (c.chartType === 'pie' || c.chartType === 'doughnut') { c.xKind = 'category'; return; }
    var kind = c.chartType === 'scatter' ? 'number' : xKind, title = st.axisX && st.axisX.title !== undefined ? st.axisX.title : null;
    if (c.xKind === kind && st.axisX) return;
    c.xKind = kind;
    st.axisX = kind === 'date' ? { show: true, title: title, timeScale: 'index', format: { kind: 'date', decimals: 0, currency: null } }
      : kind === 'number' ? { show: true, title: title, min: null, max: null, format: { kind: 'number', decimals: 1, currency: null } }
      : { show: true, title: title, format: { kind: 'text', decimals: 0, currency: null } };
  }
  /**
   * Graphique NEUF relié : `base` = graphique de la variante (workspace › buildChart), vidé de ses valeurs d'exemple puis
   * matérialisé depuis le tableau. Retourne { chart, model }.
   */
  function buildChart(base, link, table, xKind, showLegend) {
    var e = clone(base), c = e.content, st = e.style, pie = c.chartType === 'pie' || c.chartType === 'doughnut';
    e.tableLink = link; e.bindings = [];
    c.xKind = null;
    c.series = []; st.seriesStyles = {};
    delete st.axisY2;
    if (pie) { c.slices = []; st.sliceStyles = {}; } else { delete c.slices; delete st.sliceStyles; delete st.pie; }
    if (pie) c.xKind = 'category'; else { st.axisX = null; setXKind(e, xKind); }
    e.name = 'Graphique relié · ' + (table.name || 'tableau');
    e.description = 'Graphique relié au tableau « ' + (table.name || 'tableau') + ' » : il se met à jour avec lui';
    if (!pie && st.axisY) link.autoFormat = { axisY: clone(st.axisY.format || NUMBER_FORMAT) };   // format neuf = automatique
    if (!pie && st.axisY && !st.axisY.format) st.axisY.format = clone(NUMBER_FORMAT);
    var r = apply(e, table);
    if (typeof showLegend === 'boolean') st.showLegend = showLegend;
    return { chart: e, model: r.model };
  }

  /**
   * Passe de matérialisation d'une transaction du Workspace (workspace.js › commit), APRÈS recalcul des tableaux et tri :
   * chaque graphique relié relit son tableau (n'importe quelle slide, masquée ou non). Tableau absent = valeurs figées +
   * état « table-deleted » (jamais repointé). Hors de la condition enabled() du moteur de calcul : sans rapport avec lui.
   */
  function normalizeProject(before, draft) {
    var tables = {}, charts = [];
    draft.slides.forEach(function (sl) {
      sl.elements.forEach(function (e) {
        if (e.kind === 'table') tables[e.elementId] = e;
        else if (e.kind === 'chart' && e.tableLink) charts.push(e);
      });
    });
    var changed = 0;
    charts.forEach(function (ch) {
      var tb = tables[ch.tableLink.tableElementId];
      if (!tb) {
        var prev = JSON.stringify([ch.content, ch.tableLink.status || null]);
        adoptNames(ch, ch.tableLink);
        blank(ch);
        var gone = 'Tableau source supprimé : liaison rompue, aucune valeur affichée.';
        ch.tableLink.status = { state: 'broken', issues: [{ code: 'table-deleted' }], warnings: [gone], error: gone };
        if (prev !== JSON.stringify([ch.content, ch.tableLink.status])) changed += 1;
        return;
      }
      if (apply(ch, tb).changed) changed += 1;
    });
    return changed;
  }
  /** Message d'indisponibilité d'un graphique relié (rendu, contrôle des automatisations) ou null. */
  function unavailable(element) {
    var s = element && element.tableLink && element.tableLink.status;
    return s && s.error ? s.error : null;
  }
  /** Graphiques qui dépendent d'un tableau (index inverse calculé à l'exécution, jamais enregistré). */
  function dependents(project, tableElementId) {
    var out = [];
    project.slides.forEach(function (sl) { sl.elements.forEach(function (e) { if (e.kind === 'chart' && e.tableLink && e.tableLink.tableElementId === tableElementId) out.push({ slideId: sl.slideId, elementId: e.elementId }); }); });
    return out;
  }

  DM.tableChartLink = {
    VERSION: VERSION, HEADER_KEY: HEADER_KEY, LINEAR_TYPES: LINEAR_TYPES,
    analyse: analyse, apply: apply, unavailable: unavailable, buildChart: buildChart, setXKind: setXKind, axisFormatFor: axisFormatFor, normalizeProject: normalizeProject, dependents: dependents, validateLink: validateLink, defaultLink: defaultLink, grid: grid, readCell: readCell, unitOf: unitOf
  };
})(window.DeckMaker = window.DeckMaker || {});
