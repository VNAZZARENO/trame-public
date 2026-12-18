/* P10-26 : étape « Dates » des tableaux, refondue d'après le POC n°19 (docs/19 - TRAME_POC_Dates_Tableaux_PHASE_10_Multi_series.html).
   Composant d'INTERFACE : lit les cellules réelles de la sélection (clés du modèle de tableau), délègue tout calcul à DM.dateSelection (modèle pur, ancre Paris,
   fraîcheur, aucune observation future) et ne modifie JAMAIS le projet : il alimente seulement le brouillon de l'opération du panneau (règles + résultats),
   dont la validation (atomique, une opération d'historique) reste celle du panneau. Aucune commande de simulation du POC n'est reproduite.
   Parties communes réutilisables par P10-25 : frise (renderChart), raccourcis, boîte « Personnalisé », options avancées ; parties tableaux : mode Performances, résultats par cellule. */
(function (DM) {
  'use strict';
  var DS = DM.dateSelection, TD = DM.tableData;
  function esc(s) { return String(s === undefined || s === null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function fmt(t) { return t ? TD.frDate(t) : '—'; }
  function num(n) { return typeof n === 'number' && isFinite(n) ? n.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—'; }
  function pct(n) { return typeof n === 'number' && isFinite(n) ? (n > 0 ? '+' : '') + num(n * 100) + ' %' : '—'; }
  function clamp(n, a, b) { return Math.min(b, Math.max(a, n)); }
  var COLORS = { available: '#36cc96', missing: '#f5a623', outside: '#4b5261' };
  var THRESHOLDS = [0, 3, 7, 15, 30];

  var FREQS = [['source', 'Fréquence source'], ['daily', 'Quotidienne'], ['weekly', 'Hebdomadaire'], ['monthly', 'Mensuelle'], ['quarterly', 'Trimestrielle'], ['yearly', 'Annuelle']];
  var FREQ_LABELS = { source: 'Source', daily: 'Quotidienne', weekly: 'Hebdomadaire', monthly: 'Mensuelle', quarterly: 'Trimestrielle', yearly: 'Annuelle' };

  /** @param o { body, foot, cells:[{key,name,seriesId,label,frequency,source,spec, color?, initialSpec?, keep?}], readPoints(seriesId)->Promise, onChange(list), saved,
                 singleDate / legacyPeriod / evaluate : presentation et evaluation des dates propres au type de graphique,
                 chart (P10-25 : étape Dates des GRAPHIQUES, POC n°20 — période à deux bornes, fréquence des points, aucun mode Performances),
                 chartPeriod?(spec) pour les bornes du contrat hôte, allowPreset?(spec, id), fullPeriod?() pour le choix ALL,
                 fixedDragOnly? pour réserver l'édition de la frise au mode fixe } */
  function create(o) {
    var cells = o.cells, byKey = {}, destroyed = false, token = 0, CH = !!o.chart;
    cells.forEach(function (c) { byKey[c.key] = c; });
    var st = o.saved || null;
    if (!st) {
      var first = cells[0] && cells[0].spec ? DS.clone(cells[0].spec) : null;
      st = { common: first || (CH ? DS.defaultChartSpec() : DS.defaultSpec()), overrides: {}, scope: 'all', inspect: cells[0] ? cells[0].key : '', advanced: false, full: false, preview: false };
      if (!first && !CH) st.common.perf = false;
      cells.forEach(function (c) { if (c.spec && JSON.stringify(c.spec) !== JSON.stringify(st.common)) st.overrides[c.key] = DS.clone(c.spec); });
    }
    st.draft = st.scope === 'all' ? st.common : DS.clone(DS.resolveFor(st, st.scope));
    var data = {}, loaded = {}, loadError = {}, evals = {}, drag = null, chartDomain = null;
    /* P11-08 : ancre UNIQUE de cette étape (= une opération de sélection de dates) : date civile Paris à l'ouverture. Toutes ses évaluations
       (aperçu, validation) l'utilisent, même si minuit passe pendant que l'étape est ouverte ; withAnchor est synchrone (aucune fuite). */
    var pitAnchor = DM.tableData.parisNow();
    function anchored(fn) { return function () { var a = arguments, self = this; return DM.tableData.withAnchor(pitAnchor, function () { return fn.apply(self, a); }); }; }

    function ruleSpec(k) { return DS.resolveFor(st, k); }
    function commitDraft() { DS.commit(st, st.scope, st.draft); }
    function ctxOf(c) { return { frequency: c.frequency, source: c.source, flexible: true }; }
    /* Graphique : un réglage NON modifié garde sa règle enregistrée telle quelle (conventions historiques, aucune conversion silencieuse).
       flexible : confirmation humaine de cette étape seulement. L'actualisation et l'API agent n'utilisent pas ce drapeau. */
    function chartCtx(c) {
      var spec = ruleSpec(c.key);
      return { frequency: c.frequency, flexible: true, period: o.chartPeriod && o.chartPeriod(spec),
        keep: c.keep && c.initialSpec && JSON.stringify(spec) === JSON.stringify(c.initialSpec) ? c.keep : null };
    }
    var evalOf = anchored(function (c) { return o.evaluate ? o.evaluate(c, ruleSpec(c.key), data[c.seriesId] || []) : CH ? DS.evaluateChart(ruleSpec(c.key), data[c.seriesId] || [], chartCtx(c)) : DS.evaluate(ruleSpec(c.key), data[c.seriesId] || [], ctxOf(c)); });
    var bounds = anchored(function (d) {
      if (CH && o.chartPeriod) { var p = o.chartPeriod(d); return { a: p.start, b: p.end, error: p.error }; }
      return CH ? DS.chartBounds(d) : DS.bounds(d);
    });
    function evaluateAll() {
      cells.forEach(function (c) {
        if (!loaded[c.key]) { evals[c.key] = { pending: true }; return; }
        if (loadError[c.key]) { evals[c.key] = { errors: [loadError[c.key]], value: null, notes: [], perf: ruleSpec(c.key).perf, a: null, b: null }; return; }
        evals[c.key] = evalOf(c);
      });
    }
    /* Lectures DataLoader : une par source, jetons : une réponse ancienne n'écrase jamais l'état courant (destroy ou nouvelle lecture) */
    function read(fresh) {
      var my = ++token, done = {};
      cells.forEach(function (c) { loaded[c.key] = fresh ? false : loaded[c.key] || false; });
      evaluateAll(); paint();
      var pending = [];
      cells.forEach(function (c) {
        if (!done[c.seriesId]) done[c.seriesId] = Promise.resolve().then(function () { return o.readPoints(c.seriesId, fresh); });
        pending.push(done[c.seriesId].then(function (pts) { return { c: c, pts: pts }; }, function (e) { return { c: c, err: (e && e.message) || 'lecture impossible' }; }));
      });
      Promise.all(pending).then(function (all) {
        if (destroyed || my !== token) return;
        all.forEach(function (x) {
          loaded[x.c.key] = true;
          if (x.err) loadError[x.c.key] = 'DataLoader : ' + x.err + '.'; else { delete loadError[x.c.key]; data[x.c.seriesId] = x.pts; }
        });
        evaluateAll(); paint();
      });
    }
    function inspected() { return byKey[st.inspect] || cells[0]; }
    function candidates() {
      if (st.scope !== 'all') return cells.filter(function (c) { return c.key === st.scope; });
      var common = cells.filter(function (c) { return !st.overrides[c.key]; });
      return common.length ? common : cells;
    }
    function lineName(c) { return CH ? '<b style="color:' + esc(c.color || 'inherit') + '">●</b>' + esc(c.name) : '<b>' + esc(c.name) + '</b>' + esc(c.label); }

    /* ---- squelette (structure et classes du POC n°19) ---------------------------------------------------------------------------------- */
    o.body.innerHTML = CH ? chartSkeleton() :
      '<div class="modecard"><div class="mode row compact"><div><strong>Mode Performances</strong><p class="subline" data-ds="modeHint"></p></div>' +
      '<button type="button" aria-checked="false" aria-label="Mode Performances" class="toggle" role="switch" data-ds="perf"></button></div>' +
      '<div class="scopebar"><label for="dm-ds-scope">Appliquer à</label><select id="dm-ds-scope" aria-label="Cellules à paramétrer" data-ds="scope"></select>' +
      '<button type="button" class="hide" title="Reprendre le réglage commun" aria-label="Reprendre le réglage commun" data-ds="inherit">↶</button></div>' +
      '<div class="section slim"><div class="seg" role="group" aria-label="Mode"> <button type="button" data-ds="rolling">Variable</button><button type="button" data-ds="fixed">Fixe</button></div></div>' +
      '<div class="section"><div class="quickhead tight"><span class="label" data-ds="periodLabel">Période</span><button type="button" aria-expanded="false" aria-label="Options avancées" class="gear icononly" title="Options avancées" data-ds="gear">⚙</button></div>' +
      '<div class="presets" data-ds="presets"></div><div class="custombox hide" data-ds="custombox"><h4>Personnalisé</h4><div class="fields" data-ds="customFields"></div><p class="hint hide" data-ds="customHint"></p></div>' +
      '<div class="advanced hide" data-ds="advanced"><h4>Options avancées</h4><div class="field"><label for="dm-ds-threshold">Écart maximum autorisé à chaque borne</label><select id="dm-ds-threshold" data-ds="threshold"></select></div>' +
      '<p class="hint">Dernière donnée à la date demandée ou avant.</p><p class="hint" data-ds="perfmethod">Performance = (fin / début − 1).</p></div></div></div>' +
      '<div class="chartbox"><div class="row"><strong>' + (o.synthetic ? 'Projection synthétique' : 'Historique des données') + '</strong><span data-ds="duration"></span></div>' +
      '<svg aria-label="Frise temporelle de disponibilité des données" data-ds="chart" preserveAspectRatio="none" role="img" viewBox="0 0 460 110"></svg>' +
      '<div class="axis" data-ds="axis"></div><p class="chartempty hide" data-ds="empty">' + (o.synthetic ? 'Aucune projection sur cette période' : 'Aucune observation sur cette fenêtre') + '</p>' +
      '<div class="legend"><span><i style="background:#36cc96"></i>Disponible</span><span><i style="background:#f5a623"></i>Manquant</span><span><i style="background:#4b5261"></i>Hors historique</span></div>' +
      '<div class="covline"><div class="coverage" data-ds="coverage"></div><span class="covind" data-ds="covind"></span></div></div>' +
      '<div class="bounds" data-ds="bounds"></div><div class="warn hide" data-ds="warn" role="status"></div>' +
      '<div class="result" data-ds="result"></div><div class="batchstatus hide" data-ds="batchStatus" role="status"></div>' +
      '<div class="previewrow"><span>Visualiser sur la slide</span><button type="button" aria-checked="false" aria-label="Visualiser sur la slide" class="toggle" role="switch" data-act="preview"></button></div>';
    o.foot.innerHTML =
      '<div class="actions"><button type="button" data-act="cancel">Annuler</button><span class="actions-end"><span class="dm-tdp-help dm-ds-lot"><button type="button" class="lotwarn hide" data-ds="lotwarn" aria-describedby="dm-ds-lot-tip" aria-expanded="false" aria-label="Erreur de validation">!</button><span id="dm-ds-lot-tip" class="dm-tdp-help-text dm-ds-lot-tip" role="tooltip" hidden></span></span><button type="button" class="primary" data-act="apply">Valider et revenir à la grille ✓</button></span></div>';
    if (o.singleDate) { o.body.querySelector('.mode').style.display = 'none'; o.body.querySelector('[data-ds=gear]').style.display = 'none'; }
    if (o.legacyPeriod) o.body.querySelector('[data-ds=frequency]').parentNode.style.display = 'none';
    function chartSkeleton() {   // POC n°20 : pas de mode Performances ni d'options avancées ; fréquence des points ; légende sans « Marché fermé » (arbitrage)
      return '<div class="modecard">' +
        '<div class="scopebar" style="margin-top:0;padding-top:0;border-top:0"><label for="dm-ds-scope">Appliquer à</label><select id="dm-ds-scope" aria-label="Séries à paramétrer" data-ds="scope"></select>' +
        '<button type="button" class="hide" title="Reprendre le réglage commun" aria-label="Reprendre le réglage commun" data-ds="inherit">↶</button></div>' +
        '<div class="section slim"><div class="seg" role="group" aria-label="Mode"> <button type="button" data-ds="rolling">Variable</button><button type="button" data-ds="fixed">Fixe</button></div></div>' +
        '<div class="section"><div class="quickhead tight"><span class="label" data-ds="periodLabel">Période du graphique</span></div>' +
        '<div class="presets" data-ds="presets"></div><div class="custombox hide" data-ds="custombox"><h4>Personnalisé</h4><div class="fields" data-ds="customFields"></div><p class="hint hide" data-ds="customHint"></p></div></div>' +
        '<div class="section slim"><label class="label" for="dm-ds-frequency">Fréquence des points</label><select class="freqselect" id="dm-ds-frequency" data-ds="frequency" title="Dernière observation réelle de chaque période calendaire, sans interpolation.">' +
        FREQS.map(function (f) { return '<option value="' + f[0] + '">' + f[1] + '</option>'; }).join('') + '</select></div></div>' +
        '<div class="chartbox"><div class="row"><strong>' + (o.synthetic ? 'Projection synthétique' : 'Historique des données') + '</strong><span data-ds="duration"></span></div>' +
        '<svg aria-label="' + (o.synthetic ? 'Frise de projection synthétique' : 'Frise temporelle de disponibilité des données') + '" data-ds="chart" preserveAspectRatio="none" role="img" viewBox="0 0 460 110"></svg>' +
      '<div class="axis" data-ds="axis"></div><p class="chartempty hide" data-ds="empty">' + (o.synthetic ? 'Aucune projection sur cette période' : 'Aucune observation sur cette fenêtre') + '</p>' +
        (o.synthetic ? '' : '<div class="legend"><span><i style="background:#36cc96"></i>Disponible</span><span><i style="background:#f5a623"></i>Manquant</span><span><i style="background:#4b5261"></i>Hors historique</span></div>') +
        '<div class="covline"><div class="coverage" data-ds="coverage"></div><span class="covind" data-ds="covind"></span></div></div>' +
        '<div class="bounds" data-ds="bounds"></div><div class="warn hide" data-ds="warn" role="status"></div>' +
        '<div class="result" data-ds="result"></div><div class="batchstatus hide" data-ds="batchStatus" role="status"></div>' +
        '<div class="previewrow"><span>Visualiser sur la slide</span><button type="button" aria-checked="false" aria-label="Visualiser sur la slide" class="toggle" role="switch" data-act="preview"></button></div>';
    }
    function $(k) { return o.body.querySelector('[data-ds="' + k + '"]') || o.foot.querySelector('[data-ds="' + k + '"]'); }
    function setSwitch(n, v) { n.setAttribute('aria-checked', String(!!v)); }

    /* ---- rendu ------------------------------------------------------------------------------------------------------------------------------- */
    function renderCustom() {
      var d = st.draft, box = $('custombox');
      box.classList.toggle('hide', d.preset !== 'custom');
      if (d.preset !== 'custom') return;
      var f = $('customFields'), today = pitAnchor;
      f.classList.toggle('single', !d.perf);
      if (d.kind === 'fixed') {
        var input = function (key, label) { return '<div class="field"><label for="dm-ds-' + key + '">' + label + '</label><input type="date" id="dm-ds-' + key + '" data-ds-date="' + key + '" value="' + esc(d[key]) + '" min="1900-01-01" max="' + today + '"></div>'; };
        f.innerHTML = input('fixedStart', d.perf ? 'Date de début' : 'Date demandée') + (d.perf ? input('fixedEnd', 'Date de fin') : '');
        $('customHint').textContent = 'Les dates sont conservées à l’identique à chaque actualisation.';
      } else {
        var units = function (key) { return [['d', 'jour(s) avant'], ['w', 'semaine(s) avant'], ['m', 'mois avant'], ['y', 'an(s) avant']].concat(key === 'start' ? [['ytd', CH && !o.legacyPeriod ? 'Début d’année (YTD)' : 'YTD (31/12)']] : []); };
        var inp = function (key, label) {
          return '<div class="field"><label for="dm-ds-' + key + 'N">' + label + '</label><div class="offset"><input id="dm-ds-' + key + 'N" type="number" min="0" max="36500" step="1" data-ds-n="' + key + '" value="' + (Number.isFinite(d[key + 'N']) ? d[key + 'N'] : '') + '"' + (d[key + 'U'] === 'ytd' ? ' disabled' : '') + '>' +
            '<select aria-label="Unité ' + esc(label) + '" data-ds-u="' + key + '">' + units(key).map(function (u) { return '<option value="' + u[0] + '"' + (d[key + 'U'] === u[0] ? ' selected' : '') + '>' + u[1] + '</option>'; }).join('') + '</select></div></div>';
        };
        f.innerHTML = inp('start', d.perf ? 'Début · recul' : 'Date · recul') + (d.perf ? inp('end', 'Fin · recul') : '');
        $('customHint').textContent = '';
        $('customHint').classList.add('hide');
        return;
      }
      $('customHint').classList.remove('hide');
    }
    function renderChart(ev, c) {
      var d = st.draft, pts = TD.normalizePoints(o.synthetic ? ev.points || [] : data[c.seriesId] || []), valid = !ev.errors.length || ev.a && ev.b && ev.a <= ev.b, today = pitAnchor;
      var spec = ruleSpec(c.key), dom = DS.domain(d, ev, pts, st.full), lo = dom.lo, hi = dom.hi, span = DS.diff(lo, hi) || 1;
      chartDomain = [lo, hi];
      var x = function (t) { return 20 + 420 * DS.diff(lo, t) / Math.max(1, span); };
      var thr = CH || o.singleDate ? TD.tolerance(c.frequency) : d.threshold, segs = o.synthetic ? [] : DS.segments(pts, lo, hi, thr), daily = span < 30;
      var points = o.synthetic ? pts : segs.map(function (s) { return s.last; }).filter(Boolean), vals = points.map(function (p) { return p.value; });
      var min = vals.length ? Math.min.apply(null, vals) : 0, max = vals.length ? Math.max.apply(null, vals) : 1;
      var y = function (v) { return 70 - 45 * (v - min) / Math.max(0.1, max - min); };
      var svg = '<defs><clipPath id="dm-ds-clip"><rect x="19" y="8" width="422" height="88" rx="2"/></clipPath></defs><rect x="20" y="8" width="420" height="85" rx="4" fill="var(--ds-plot)"/>';
      var a = ev.a, b = ev.b;
      var editable = !o.fixedDragOnly || d.kind === 'fixed';
      if (valid && a && b) {
        var l = clamp(x(a), 20, 440), r = clamp(x(b), 20, 440);
        if (d.perf) svg += '<rect x="' + l + '" y="8" width="' + Math.max(1, r - l) + '" height="85" fill="#b49aff" opacity=".11"/><rect x="' + l + '" y="8" width="' + Math.max(1, r - l) + '" height="85" fill="none" stroke="#b49aff" stroke-dasharray="4 4"/>' +
          (CH && editable ? '<rect data-handle="move" x="' + l + '" y="8" width="' + Math.max(1, r - l) + '" height="85" fill="transparent" style="cursor:grab"><title>Déplacer la période</title></rect>' : '');
        else svg += '<rect x="' + (l - 2) + '" y="8" width="4" height="85" fill="#b49aff" opacity=".3"/>';
      }
      [25, 48, 71].forEach(function (yv) { svg += '<path d="M20 ' + yv + 'H440" stroke="var(--ds-grid)" stroke-width=".7"/>'; });
      var path = '', lastPoint = null;
      segs.forEach(function (q) {
        if (!q.last) { if (q.counts.missing || q.counts.outside) lastPoint = null; return; }
        var p = q.last, connect = lastPoint && !q.counts.missing && !q.counts.outside;
        path += (connect ? 'L' : 'M') + x(p.date).toFixed(2) + ' ' + y(p.value).toFixed(2) + ' ';
        lastPoint = q.counts.missing || q.counts.outside ? null : p;
      });
      if (o.synthetic) path = pts.map(function (p, i) {
        return (i ? 'L' : 'M') + x(p.date).toFixed(2) + ' ' + y(p.value).toFixed(2);
      }).join(' ');
      svg += '<path d="' + path + '" fill="none" stroke="#36cc96" stroke-width="1.8" clip-path="url(#dm-ds-clip)"/>';
      segs.forEach(function (q) {
        var cn = q.counts, color = cn.missing ? 'missing' : cn.outside ? 'outside' : 'available';
        if (q.last && (daily || segs.length <= 20)) svg += '<circle cx="' + x(q.last.date) + '" cy="' + y(q.last.value) + '" r="' + (daily ? 3 : 2) + '" fill="#36cc96"/>';
        var l2 = Math.max(20, x(q.s) - 210 / Math.max(1, span)), r2 = Math.min(440, x(q.e) + 210 / Math.max(1, span));
        svg += '<rect x="' + l2 + '" y="97" width="' + Math.max(1, r2 - l2 - 0.8) + '" height="8" rx="1" fill="' + COLORS[color] + '"></rect>';
        if (daily) svg += '<circle cx="' + x(q.s) + '" cy="101" r="3.4" fill="' + COLORS[color] + '" pointer-events="none"/>';
      });
      var tickCount = Math.min(3, span + 1), ticks = [], i;
      for (i = 0; i < tickCount; i++) ticks.push(DS.addDays(lo, Math.round(span * i / Math.max(1, tickCount - 1))));
      var labels = ticks.map(function (t, i2) {
        var align = i2 === 0 ? 'start' : i2 === ticks.length - 1 ? 'end' : 'mid';
        return '<span class="' + align + '" style="left:' + (x(t) / 460 * 100).toFixed(2) + '%">' + fmt(t) + '</span>';
      }).join('');
      var axis = $('axis'); if (axis) axis.innerHTML = labels;
      var empty = $('empty'); if (empty) empty.classList.toggle('hide', !!points.length);
      if (valid && a && b && editable) {
        (d.perf ? [['start', a], ['end', b]] : [['start', a]]).forEach(function (h) {
          var xx = clamp(x(h[1]), 20, 440);
          svg += '<g class="grip" data-handle="' + h[0] + '" role="slider" tabindex="0" aria-label="' + (h[0] === 'start' ? 'Début ou date' : 'Fin de période') + '" aria-valuemin="' + lo + '" aria-valuemax="' + hi + '" aria-valuenow="' + h[1] + '" aria-valuetext="' + fmt(h[1]) + '">' +
            '<rect x="' + (xx - 9) + '" y="3" width="18" height="92" fill="transparent"/><rect x="' + (xx - 3.5) + '" y="4" width="7" height="92" rx="3" fill="#b49aff"/><path d="M' + (xx - 1) + ' 44v13m2-13v13" stroke="#443263" stroke-width=".7"/></g>';
        });
      }
      $('chart').innerHTML = svg;
      $('duration').textContent = valid && a ? (d.perf ? DS.diff(a, b) + ' jours calendaires' : '1 date sélectionnée') : 'Dates invalides';
      void daily;
      var counts = { available: 0, missing: 0, outside: 0 };
      if (!o.synthetic && valid && a && b && DS.diff(a, b) <= 36525) for (var t = a; t <= b; t = DS.addDays(t, 1)) counts[DS.availabilityOf(pts, t, thr)]++;
      $('coverage').textContent = o.synthetic ? points.length + ' points projetés' : valid && a ? (d.perf ? 'Disponibles : ' + counts.available + (counts.missing ? ' · Manquantes : ' + counts.missing : '') + (counts.outside ? ' · Hors historique : ' + counts.outside : '')
        : 'Historique : ' + fmt(pts[0] && pts[0].date) + ' → ' + fmt(pts.length && pts[pts.length - 1].date)) : '';
      // P12-25 : « Couverture : X/Y » (purement informatif, jamais un calcul de données) ; « n/d » si le nombre attendu n'est pas connaissable
      var covEl = $('covind');
      if (covEl) {
        var cov = o.synthetic || !d.perf ? null : !(valid && a && b) ? { state: 'unavailable', reason: 'Période invalide.' }
          : DS.coverage(data[c.seriesId] || [], a, b, { frequency: c.frequency, equity: c.equity, calendarDates: c.calendarDates, truncated: Array.isArray(data[c.seriesId]) && data[c.seriesId].length >= TD.POINTS_LIMIT });
        covEl.textContent = cov ? 'Couverture : ' + (cov.state === 'ok' ? cov.have + '/' + cov.expected : 'n/d') : '';
        if (cov) covEl.title = cov.state === 'ok' ? (cov.basis === 'estimate252' ? 'Estimation : 252 séances par an rapportées à la période (aucun calendrier de cotation disponible), nombre attendu approximatif' + (cov.have > cov.expected ? ' ; il y a plus d’observations que de séances estimées' : '') : cov.basis === 'calendar' ? 'Observations disponibles / dates attendues du calendrier de cotation' : 'Périodes d’observation entières de la période contenant une donnée / périodes attendues (fréquence native de la série)') : cov.reason;
        else covEl.removeAttribute('title');
        covEl.setAttribute('data-state', cov ? cov.state : 'none');
      }
      void today; void spec;
    }
    function renderBounds(ev) {
      var d = st.draft;
      $('bounds').classList.toggle('single', !d.perf);
      var card = function (label, t, ob) {
        return '<div class="boundcard"><span class="cap">' + label + '</span><b>' + fmt(t) + '</b><div class="data">' + (o.synthetic ? 'Date effective : ' : 'Data disponible au : ') + '<strong>' + fmt(ob && ob.observed) + '</strong></div><div class="val">' + num(ob && ob.value) + '</div>' +
          (ob && ob.observed && t > ob.observed ? '<div class="gap">Écart : ' + DS.diff(ob.observed, t) + ' j</div>' : '') + '</div>';
      };
      $('bounds').innerHTML = ev.pending ? '' : card(d.perf ? 'Début' : 'Date', ev.a, ev.first) + (d.perf ? card('Fin', ev.b, ev.last) : '');
      var w = $('warn');
      var errs = ev.errors || [], notes = ev.notes || [];
      w.classList.toggle('hide', !!errs.length || !notes.length);
      w.classList.remove('error');
      w.textContent = errs.length ? '' : notes.join(' ');
    }
    function resultLine(c) {
      var e = evals[c.key], r = ruleSpec(c.key), val = e && e.value;
      var col = val == null ? 'var(--ds-orange)' : r.perf ? (val > 0 ? 'var(--ds-green)' : val < 0 ? 'var(--ds-red)' : 'var(--ds-text)') : 'var(--ds-text)';
      var txt = e && e.pending ? 'Lecture…' : val == null ? 'Indisponible' : r.perf ? pct(val) : num(val);
      var tip = e && e.errors && e.errors.length ? e.errors.join(' ') : 'Modifier ' + c.name;
      return '<button type="button" class="resultline" data-ds-edit="' + esc(c.key) + '" title="' + esc(tip) + '"><span class="rname">' + lineName(c) + '</span><span class="rtype">' + (st.overrides[c.key] ? 'Perso.' : 'Commun') + '</span><span class="rvalue" style="color:' + col + '">' + txt + '</span></button>';
    }
    function renderResults() {
      if (CH) return renderChartResults();
      var res = $('result'), multi = st.scope === 'all' && cells.length > 1;
      var bad = cells.filter(function (c) { var e = evals[c.key]; return e && !e.pending && e.value == null; });
      var pending = cells.some(function (c) { return evals[c.key] && evals[c.key].pending; });
      res.classList.toggle('multi', multi);
      if (multi) {
        var same = cells.every(function (c) { return ruleSpec(c.key).perf === ruleSpec(cells[0].key).perf; });
        var title = same ? (ruleSpec(cells[0].key).perf ? 'Performances cumulées' : 'Niveaux') : 'Résultats';
        res.innerHTML = '<div class="resulthead">' + title + '<span>' + (cells.length - bad.length) + '/' + cells.length + ' disponibles</span></div>' + cells.map(resultLine).join('');
      } else {
        var c = st.scope === 'all' ? cells[0] : byKey[st.scope] || cells[0], e = evals[c.key] || {}, r = ruleSpec(c.key), v = e.value;
        var color = v == null ? 'var(--ds-muted)' : r.perf ? (v > 0 ? 'var(--ds-green)' : v < 0 ? 'var(--ds-red)' : 'var(--ds-text)') : 'var(--ds-text)';
        var note = e.pending ? 'Lecture du DataLoader.' : v == null ? '' : r.perf ? 'Calcul sur les dates disponibles.' : 'Data disponible au plus proche.';
        res.innerHTML = '<div class="cap">' + (r.perf ? 'Performance cumulée' : 'Niveau') + '</div><div class="number" style="color:' + color + '">' + (e.pending ? 'Lecture…' : v == null ? 'Non disponible' : r.perf ? pct(v) : num(v)) + '</div>' +
          (note ? '<div class="note">' + note + '</div>' : '');
      }
      markLot(bad, pending, 'Aucune liaison ne sera enregistrée tant que le lot est invalide.');
      var apply = o.foot.querySelector('[data-act=apply]');
      if (apply) apply.disabled = !!bad.length || pending;
    }
    /* Graphique (POC n°20) : nombre de points réellement utilisés par série, fréquence, réglage commun / personnalisé */
    function partial(e) { return e && ((e.confirmations && e.confirmations.length) || (e.raw && e.raw.length && (DS.diff(e.a, e.raw[0].date) > 7 || DS.diff(e.raw[e.raw.length - 1].date, e.b) > 7))); }
    function renderChartResults() {
      var res = $('result'), multi = st.scope === 'all';
      var bad = cells.filter(function (c) { var e = evals[c.key]; return e && !e.pending && e.value == null; });
      var pending = cells.some(function (c) { return evals[c.key] && evals[c.key].pending; });
      var n = function (v) { return v.toLocaleString('fr-FR'); };
      res.classList.toggle('multi', multi);
      if (multi) {
        res.innerHTML = '<div class="resulthead">Points affichés<span>' + (cells.length - bad.length) + '/' + cells.length + ' séries disponibles</span></div>' + cells.map(function (c) {
          var e = evals[c.key] || {}, r = ruleSpec(c.key), tip = (e.errors || []).join(' ') || (e.notes || []).join(' ') || FREQ_LABELS[r.freq];
          return '<button type="button" class="resultline" data-ds-edit="' + esc(c.key) + '" title="' + esc(tip) + '"><span class="rname">' + lineName(c) + (partial(e) ? ' <span style="color:var(--ds-orange)" title="Historique partiel">⚠</span>' : '') + '</span>' +
            '<span class="rtype">' + (st.overrides[c.key] ? 'Perso.' : 'Commun') + ' · ' + FREQ_LABELS[r.freq] + '</span><span class="rvalue" style="color:' + (e.value == null ? 'var(--ds-orange)' : 'var(--ds-green)') + '">' +
            (e.pending ? 'Lecture…' : e.value == null ? 'Indisponible' : n(e.value) + ' pts') + '</span></button>';
        }).join('');
      } else {
        var c = byKey[st.scope] || cells[0], e = evals[c.key] || {};
        res.innerHTML = '<div class="cap">Points affichés · ' + esc(c.name) + '</div><div class="number" style="color:var(--ds-green)">' + (e.pending ? 'Lecture…' : e.value == null ? '—' : n(e.value)) + '</div>' +
          '<div class="note">' + (e.pending ? (o.synthetic ? 'Calcul de la projection.' : 'Lecture du DataLoader.') : e.points && e.points.length ? fmt(e.points[0].date) + ' → ' + fmt(e.points[e.points.length - 1].date) : 'Aucune observation') + '</div>';
      }
      markLot(bad, pending, 'Aucune modification enregistrée.');
    }
    function markLot(bad, pending, phrase) {
      var w = $('lotwarn'), tip = o.foot.querySelector('.dm-ds-lot-tip');
      var warns = bad.length ? [] : cells.filter(function (c) {
        var e = evals[c.key];
        return e && !e.pending && e.value != null && e.confirmations && e.confirmations.length && !(e.errors && e.errors.length);
      });
      var msg = bad.length ? bad.map(function (c) {
        var e = evals[c.key], detail = e && e.errors && e.errors.length ? e.errors.join(' ') : '';
        return c.name + (detail ? ' — ' + detail : '');
      }).join(' · ') + '. ' + phrase : warns.map(function (c) {
        return c.name + ' — ' + evals[c.key].confirmations.map(function (x) {
          return x.bound + ' : demandée ' + fmt(x.requested) + ', observation ' + fmt(x.observed) + ', écart ' + x.gapDays + ' j (seuil ' + x.threshold + ' j)';
        }).join(' ');
      }).join(' · ');
      if (w) {
        w.classList.toggle('hide', !bad.length && !warns.length);
        w.classList.toggle('is-warn', !bad.length && !!warns.length);
        w.setAttribute('aria-label', msg || (bad.length ? 'Erreur de validation' : 'Avertissement de données incomplètes'));
      }
      if (tip) {
        tip.textContent = msg;
        tip.classList.toggle('is-warn', !bad.length && !!warns.length);
        if (!bad.length && !warns.length) tip.hidden = true;
      }
      var apply = o.foot.querySelector('[data-act=apply]');
      if (apply) apply.disabled = !!bad.length || pending;
    }
    function paint() {
      if (destroyed) return;
      var d = st.draft, c = inspected(), ev = evals[c.key] || { errors: [], notes: [], pending: true };
      // la frise suit le réglage ÉDITÉ (brouillon) sur la source inspectée ; le brouillon peut concerner plusieurs cellules (réglage commun)
      var ed = CH || d.perf === (ruleSpec(c.key).perf) ? ev : (loaded[c.key] ? DS.evaluate(d, data[c.seriesId] || [], ctxOf(c)) : ev);
      if (st.scope === 'all' && st.overrides[c.key]) { var alt = candidates()[0]; if (alt) { st.inspect = alt.key; c = alt; ed = evals[c.key] || ev; } }
      if (!CH) setSwitch($('perf'), d.perf);
      var scope = $('scope'), label = function (x) { return CH ? esc(x.name) : esc(x.name) + ' · ' + esc(x.label); };
      var nCommon = cells.filter(function (x) { return !st.overrides[x.key]; }).length;
      scope.innerHTML = '<option value="all">' + (nCommon === cells.length ? (o.singleDate ? 'Toutes les parts (' : CH ? 'Toutes les séries (' : 'Toutes les cellules (') + cells.length + ')' : 'Réglage commun (' + nCommon + '/' + cells.length + ')') + '</option>' +
        cells.map(function (x) { return '<option value="' + esc(x.key) + '">' + label(x) + '</option>'; }).join('');
      scope.value = st.scope;
      $('inherit').classList.toggle('hide', st.scope === 'all' || !st.overrides[st.scope]);
      if (!CH) $('modeHint').textContent = d.perf ? 'Calculer la variation sur une période' : 'Afficher le niveau à une date';
      $('rolling').classList.toggle('active', d.kind === 'rolling'); $('fixed').classList.toggle('active', d.kind === 'fixed');
      $('rolling').setAttribute('aria-pressed', String(d.kind === 'rolling')); $('fixed').setAttribute('aria-pressed', String(d.kind === 'fixed'));
      $('periodLabel').textContent = CH ? 'Période du graphique' : d.perf ? 'Période de performance' : 'Date';
      if (CH) $('frequency').value = d.freq || 'source';   // P12-16 : défaut = fréquence source
      $('presets').innerHTML = DS.PRESETS.filter(function (p) { return p[0] !== '10y' && (!d.perf || ['today', 'latest'].indexOf(p[0]) < 0) && (d.kind !== 'fixed' || p[0] !== 'latest') && (!o.allowPreset || o.allowPreset(d, p[0])); })
        .map(function (p) {
          var all = !o.singleDate && p[0] === 'ytd' ? '<button type="button" data-ds-preset="all" aria-pressed="' + (d.preset === 'all') + '" class="' + (d.preset === 'all' ? 'active' : '') + '">ALL</button>' : '';
          return all + '<button type="button" data-ds-preset="' + p[0] + '" aria-pressed="' + (p[0] === d.preset) + '" class="' + (p[0] === d.preset ? 'active ' : '') + (p[0] === 'custom' ? 'custom' : '') + '">' + p[1] + '</button>';
        }).join('');
      renderCustom();
      if (!CH) {
      $('advanced').classList.toggle('hide', !st.advanced); $('gear').setAttribute('aria-expanded', String(st.advanced));
      var th = $('threshold'), ths = THRESHOLDS.indexOf(d.threshold) < 0 ? THRESHOLDS.concat([d.threshold]).sort(function (a2, b2) { return a2 - b2; }) : THRESHOLDS;
      th.innerHTML = ths.map(function (n) { return '<option value="' + n + '">' + (n === 0 ? '0 jour · date exacte' : n + ' jours') + '</option>'; }).join(''); th.value = String(d.threshold);
      $('perfmethod').classList.toggle('hide', !d.perf);
      }
      if (ed.pending) { $('chart').innerHTML = ''; $('bounds').innerHTML = ''; $('warn').classList.add('hide'); } else { renderChart(ed, c); renderBounds(ed); }
      renderResults();
      var prevBtn = o.body.querySelector('[data-act=preview]') || o.foot.querySelector('[data-act=preview]');
      if (prevBtn) setSwitch(prevBtn, o.isPreview ? o.isPreview() : st.preview);   // état RÉEL de l'aperçu du panneau
      if (o.onChange) o.onChange(cells.map(function (x) { return { key: x.key, spec: ruleSpec(x.key), ev: evals[x.key] }; }));
    }
    function update() { commitDraft(); evaluateAll(); paint(); }

    /* ---- actions ----------------------------------------------------------------------------------------------------------------------------- */
    function setPreset(k) {
      var d = st.draft;
      if (k === 'all') {
        if (o.fullPeriod) {
          var full = o.fullPeriod();
          if (!full) return;
          d.preset = 'all';
          if (d.kind === 'fixed') { d.fixedStart = full.start; d.fixedEnd = full.end; }
          st.full = false; update(); return;
        }
        var src = inspected(), pts = TD.normalizePoints(data[src.seriesId] || []);
        if (!pts.length) return;
        var start = pts[0].date, end = pitAnchor;
        if (!start || start > end) return;
        d.kind = 'fixed'; d.preset = 'all'; d.fixedStart = start; d.fixedEnd = d.perf ? end : start;
        st.full = false; update(); return;
      }
      if (k === 'custom') { d.preset = k; st.full = false; update(); return; }
      var p = DS.preset(k); if (!p) return;
      d.preset = k; d.startN = p[2]; d.startU = p[3]; d.endN = 0; d.endU = 'd';
      if (d.kind === 'fixed') { var b = bounds(Object.assign({}, d, { kind: 'rolling' })); d.fixedStart = b.a || ''; d.fixedEnd = d.perf ? pitAnchor : (b.a || ''); }
      st.full = false; update();
    }
    function setKind(k) {
      var d = st.draft; if (k === d.kind) return;
      var b = bounds(d), t = pitAnchor;
      if (k === 'fixed') { d.fixedStart = b.a || ''; d.fixedEnd = b.b || b.a || ''; d.kind = k; if (d.preset === 'latest') d.preset = 'custom'; }
      else { d.kind = k; d.startN = b.a ? Math.max(0, DS.diff(b.a, t)) : 0; d.startU = 'd'; d.endN = b.b ? Math.max(0, DS.diff(b.b, t)) : 0; d.endU = 'd'; d.preset = 'custom'; }
      st.full = false; update();
    }
    function setPerf(v) {
      var d = st.draft; if (d.perf === v) return;
      d.perf = v;
      if (v && ['today', 'latest'].indexOf(d.preset) >= 0) { setPreset('5d'); return; }
      if (v && d.kind === 'fixed' && !(d.fixedEnd > d.fixedStart)) { d.fixedEnd = pitAnchor; if (d.fixedStart === d.fixedEnd) d.fixedStart = DS.addDays(d.fixedEnd, -5); d.preset = 'custom'; }
      if (!v && d.preset === 'custom' && d.kind === 'fixed') d.fixedEnd = d.fixedStart;
      update();
    }
    function selectScope(id) {
      commitDraft(); st.scope = id;
      if (id !== 'all') st.inspect = id; else if (st.overrides[st.inspect]) { var alt = cells.filter(function (c) { return !st.overrides[c.key]; })[0]; if (alt) st.inspect = alt.key; }
      st.draft = id === 'all' ? st.common : DS.clone(DS.resolveFor(st, id));
      st.advanced = false; st.full = false; evaluateAll(); paint();
    }
    function setHandle(key, t) {
      var d = st.draft, b = bounds(d), a = b.a, e = b.b; if (!a || !e) return;
      var today = pitAnchor; t = t < '1900-01-01' ? '1900-01-01' : t > today ? today : t;
      if (key === 'move' && drag && drag.from) {   // POC n°20 : la fenêtre entière se déplace, durée conservée, jamais au-delà d'aujourd'hui
        var shift = DS.diff(drag.from, t), len = DS.diff(drag.a, drag.b);
        e = DS.addDays(drag.b, shift); if (e > today) e = today; if (e < '1900-01-01') e = '1900-01-01';
        a = DS.addDays(e, -len);
      } else if (d.perf) { if (key === 'start') a = t > e ? e : t; else e = t < a ? a : t; } else a = e = t;
      d.preset = 'custom';
      if (d.kind === 'fixed') { d.fixedStart = a; d.fixedEnd = e; } else { d.startN = DS.diff(a, today); d.startU = 'd'; d.endN = DS.diff(e, today); d.endU = 'd'; }
      update();
    }
    var B = o.body, F = o.foot;
    B.addEventListener('click', function (ev) {
      var t = ev.target, n;
      if ((n = t.closest('[data-ds-edit]'))) return selectScope(n.getAttribute('data-ds-edit'));
      if ((n = t.closest('[data-ds-preset]'))) return setPreset(n.getAttribute('data-ds-preset'));
      if ((n = t.closest('[data-ds]'))) {
        var k = n.getAttribute('data-ds');
        if (k === 'perf') return setPerf(!st.draft.perf);
        if (k === 'rolling' || k === 'fixed') return setKind(k);
        if (k === 'gear') { st.advanced = !st.advanced; return paint(); }
        if (k === 'zoomout') { st.full = true; return paint(); }
        if (k === 'zoomin') { st.full = false; return paint(); }
        if (k === 'inherit') { if (st.scope === 'all') return; DS.inherit(st, st.scope); st.draft = DS.clone(st.common); return update(); }
      }
    });
    B.addEventListener('change', function (ev) {
      var t = ev.target, d = st.draft;
      if (t.matches('[data-ds=scope]')) return selectScope(t.value);
      if (t.matches('[data-ds=inspect]')) { st.inspect = t.value; st.full = false; return paint(); }
      if (t.matches('[data-ds=threshold]')) { d.threshold = Number(t.value); return update(); }
      if (t.matches('[data-ds=frequency]')) { d.freq = t.value; return update(); }
      if (t.matches('[data-ds-date]')) { d[t.getAttribute('data-ds-date')] = t.value; return update(); }
      if (t.matches('[data-ds-n]')) { var kk = t.getAttribute('data-ds-n'); d[kk + 'N'] = t.value === '' ? NaN : Math.max(0, Math.min(36500, Math.floor(Number(t.value)))); return update(); }
      if (t.matches('[data-ds-u]')) { d[t.getAttribute('data-ds-u') + 'U'] = t.value; return update(); }
    });
    F.addEventListener('click', function (ev) { var n = ev.target.closest('[data-ds-edit]'); if (n) selectScope(n.getAttribute('data-ds-edit')); });
    var lot = o.foot.querySelector('.dm-ds-lot');
    function showLot(show) {
      var btn = $('lotwarn'), tip = o.foot.querySelector('.dm-ds-lot-tip');
      if (!btn || !tip || btn.classList.contains('hide')) return;
      btn.setAttribute('aria-expanded', String(!!show)); tip.hidden = !show;
      if (show) {
        var box = btn.getBoundingClientRect();
        var left = Math.max(8, Math.min(box.left, window.innerWidth - tip.offsetWidth - 8));
        var top = box.top - tip.offsetHeight - 6;
        tip.style.left = left + 'px';
        tip.style.top = (top > 8 ? top : box.bottom + 6) + 'px';
      }
    }
    if (lot) {
      lot.addEventListener('pointerover', function () { showLot(true); });
      lot.addEventListener('pointerout', function (e) { if (!lot.contains(e.relatedTarget)) showLot(false); });
      lot.addEventListener('focusin', function () { showLot(true); });
      lot.addEventListener('focusout', function (e) { if (!lot.contains(e.relatedTarget)) showLot(false); });
    }
    var chart = $('chart');
    chart.addEventListener('pointerdown', function (e) {
      if (o.fixedDragOnly && st.draft.kind !== 'fixed') return;
      var g = e.target.closest('[data-handle]'); if (!g) return;
      e.preventDefault();
      drag = { key: g.getAttribute('data-handle'), domain: chartDomain.slice(), matrix: chart.getScreenCTM().inverse() };
      if (drag.key === 'move') {
        var bb = bounds(st.draft), x0 = new DOMPoint(e.clientX, e.clientY).matrixTransform(drag.matrix).x;
        drag.a = bb.a; drag.b = bb.b; drag.from = DS.addDays(drag.domain[0], Math.round(clamp((x0 - 20) / 420, 0, 1) * DS.diff(drag.domain[0], drag.domain[1])));
      }
      chart.setPointerCapture(e.pointerId);
    });
    chart.addEventListener('pointermove', function (e) {
      if (!drag) return;
      var x = new DOMPoint(e.clientX, e.clientY).matrixTransform(drag.matrix).x;
      var span = DS.diff(drag.domain[0], drag.domain[1]), t = DS.addDays(drag.domain[0], Math.round(clamp((x - 20) / 420, 0, 1) * span));
      setHandle(drag.key, t);
    });
    ['pointerup', 'pointercancel', 'lostpointercapture'].forEach(function (n) { chart.addEventListener(n, function () { drag = null; }); });
    chart.addEventListener('keydown', function (e) {
      if (o.fixedDragOnly && st.draft.kind !== 'fixed') return;
      var g = e.target.closest('[data-handle]'); if (!g || ['ArrowLeft', 'ArrowRight'].indexOf(e.key) < 0) return;
      e.preventDefault();
      var key = g.getAttribute('data-handle'), b = bounds(st.draft), cur = key === 'start' ? b.a : b.b;
      if (cur) setHandle(key, DS.addDays(cur, (e.key === 'ArrowLeft' ? -1 : 1) * (e.shiftKey ? 7 : 1)));
      var again = chart.querySelector('[data-handle="' + key + '"]'); if (again) again.focus();
    });

    evaluateAll(); paint(); read(false);
    return {
      state: st, results: function () { return cells.map(function (c) { return { key: c.key, spec: ruleSpec(c.key), ev: evals[c.key] }; }); },
      reread: function () { read(true); }, refresh: paint,
      destroy: function () { destroyed = true; token++; commitDraft(); }
    };
  }
  function acceptPartial(rows) {
    return (rows || []).filter(function (e) {
      var ev = e.ev || {};
      return ev.value != null && (!ev.errors || !ev.errors.length) && ev.confirmations && ev.confirmations.length;
    });
  }
  /** null : rien à confirmer, ou déjà confirmé pour ces observations. Promise : popup. 'wait' : popup déjà ouverte. */
  function confirmPartial(op, read) {
    var list = acceptPartial(read());
    var stamp = DS.partialStamp(list);
    if (!list.length || op.partialStamp === stamp) return null;
    if (op.asking) return 'wait';
    op.asking = true;
    return askPartial(DS.partialSummary(list)).then(function (ok) {
      op.asking = false;
      if (!ok) return 'cancel';
      if (DS.partialStamp(acceptPartial(read())) !== stamp) {
        op.partialStamp = null;
        op.error = 'Les paramètres ou les observations ont changé. Vérifiez à nouveau avant de confirmer.';
        return 'stale';
      }
      op.partialStamp = stamp;
      return 'go';
    });
  }
  function askPartial(summary) {
    var s = summary || { lines: [] };
    if (!s.lines.length) return Promise.resolve(true);
    return new Promise(function (resolve) {
      var one = s.lines.length === 1, shown = s.lines.slice(0, 4), extra = s.lines.length - shown.length;
      var overlay = document.createElement('div');
      overlay.className = 'dm-workspace-overlay';
      var box = document.createElement('div');
      box.className = 'dm-workspace-dialog dm-partial-dialog';
      box.setAttribute('role', 'dialog');
      box.setAttribute('aria-modal', 'true');
      box.setAttribute('aria-labelledby', 'dm-partial-title');
      var facts;
      if (one) {
        var L = s.lines[0];
        var asked = L.bound === 'Début' ? 'Date de début demandée' : (L.bound === 'Date demandée' || L.bound === 'Date' ? 'Date demandée' : 'Date de fin demandée');
        facts = '<dl class="dm-partial-facts"><div><dt>Période demandée</dt><dd>' + esc(L.period) + '</dd></div>' +
          '<div><dt>' + esc(asked) + '</dt><dd>' + esc(fmt(L.requested)) + '</dd></div>' +
          '<div><dt>' + (L.bound === 'Date commune X/Y' ? 'Dernière date commune X/Y utilisée' : 'Dernière observation disponible') + '</dt><dd>' + esc(fmt(L.observed)) + '</dd></div>' +
          '<div><dt>Écart</dt><dd>' + esc(String(L.gapDays)) + ' jours calendaires</dd></div></dl>';
      } else {
        facts = '<ul class="dm-partial-list">' + shown.map(function (L) {
          return '<li><strong>' + esc(L.name) + '</strong> · ' + esc(L.bound) + ' ' + esc(fmt(L.requested)) + ' → observation ' + esc(fmt(L.observed)) + ' · écart ' + esc(String(L.gapDays)) + ' j</li>';
        }).join('') + (extra ? '<li>et ' + extra + ' autre' + (extra > 1 ? 's' : '') + '</li>' : '') + '</ul>';
      }
      box.innerHTML = '<div class="dm-workspace-dialog__head"><span class="dm-workspace-dialog__icon dm-workspace-dialog__icon--warning" aria-hidden="true">' +
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/></svg></span>' +
        '<h2 class="dm-workspace-dialog__title" id="dm-partial-title">Données partiellement disponibles</h2></div>' +
        '<div class="dm-workspace-dialog__body"><p>Certaines observations sont manquantes sur la période sélectionnée.</p>' + facts +
        '<p>' + esc(s.explanation || '') + '</p>' +
        (s.contractBlock ? '<p>Votre confirmation vaut pour cette opération et ces observations uniquement ; une nouvelle observation devra être confirmée à nouveau.</p>' : '') +
        '<p>Souhaitez-vous continuer ?</p></div>' +
        '<div class="dm-workspace-dialog__foot"><button type="button" class="dm-ui-btn" data-partial="no">Annuler</button><button type="button" class="dm-ui-btn dm-ui-btn--primary" data-partial="yes">Confirmer et continuer</button></div>';
      overlay.appendChild(box);
      document.body.appendChild(overlay);
      var no = box.querySelector('[data-partial=no]'), yes = box.querySelector('[data-partial=yes]');
      function finish(ok) {
        document.removeEventListener('keydown', onKey, true);
        if (overlay.parentNode) overlay.parentNode.removeChild(overlay);
        resolve(!!ok);
      }
      function onKey(e) {
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); finish(false); return; }
        if (e.key !== 'Tab') return;
        var f = [no, yes], i = f.indexOf(document.activeElement);
        e.preventDefault();
        f[(i + (e.shiftKey ? -1 : 1) + f.length) % f.length].focus();
      }
      document.addEventListener('keydown', onKey, true);
      overlay.addEventListener('pointerdown', function (e) { if (e.target === overlay) finish(false); });
      no.addEventListener('click', function () { finish(false); });
      yes.addEventListener('click', function () { finish(true); });
      yes.focus();
    });
  }
  DM.tableDatesStep = { create: create, confirmPartial: confirmPartial, askPartial: askPartial };
})(window.DeckMaker = window.DeckMaker || {});
