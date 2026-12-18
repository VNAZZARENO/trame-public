/* P10-26 : modèle PUR de la sélection de dates (aucun DOM, aucun réseau, aucune écriture de projet).
   Composants COMMUNS (réutilisables par P10-25, sans dépendance au moteur de cellules) :
     PRESETS, bounds(), toRules()/fromRules(), disponibilité (availabilityOf, domain, segments), evaluate() avec fraîcheur.
   Spécifiques aux TABLEAUX : mode Performances (variation de niveau), résultats par cellule, réglage commun / individuel (resolveFor, commit, inherit).
   Ancre des règles variables : date du jour à Paris (TD.parisToday), jamais la dernière observation. Aucune observation postérieure à la date demandée. */
(function (DM) {
  'use strict';
  var TD = DM.tableData;
  var MAX_THRESHOLD = 400;
  /* [id, libellé, n, unité] — mêmes raccourcis, même ordre que le POC n°19 ; d = jours, m = mois, y = années. */
  var PRESETS = [['today', 'Aujourd’hui', 0, 'd'], ['1d', '1J', 1, 'd'], ['5d', '5J', 5, 'd'], ['7d', '7J', 7, 'd'], ['15d', '15J', 15, 'd'], ['1m', '1M', 1, 'm'], ['3m', '3M', 3, 'm'],
    ['6m', '6M', 6, 'm'], ['1y', '1A', 1, 'y'], ['2y', '2A', 2, 'y'], ['3y', '3A', 3, 'y'], ['5y', '5A', 5, 'y'], ['10y', '10A', 10, 'y'], ['ytd', 'YTD', 0, 'ytd'], ['latest', 'Dernière dispo.', 0, 'd'], ['custom', 'Personnalisé', 0, 'd']];
  function preset(id) { return PRESETS.filter(function (p) { return p[0] === id; })[0] || null; }
  function clone(x) { return JSON.parse(JSON.stringify(x)); }
  function defaultSpec() { return { perf: true, kind: 'rolling', preset: '5d', startN: 5, startU: 'd', endN: 0, endU: 'd', fixedStart: '', fixedEnd: '', threshold: 7 }; }
  function today() { return TD.parisToday(); }   // horloge de référence de l'interface (Paris) ; evaluate() accepte la même ancre que TD (drapeau de test)
  function addDays(iso, n) { var d = TD.parseDay(iso); return d ? new Date(d.getTime() + n * 86400000).toISOString().slice(0, 10) : null; }
  function diff(a, b) { return Math.round((TD.parseDay(b).getTime() - TD.parseDay(a).getTime()) / 86400000); }

  /** Règle de contrat (dateRule) d'une borne relative : semaine -> 7 × jours (aucune nouvelle unité côté contrat). */
  function ruleOf(n, u) {
    if (u === 'ytd') return { kind: 'ytd' };
    if (!Number.isInteger(n)) return { kind: 'offset', n: n, unit: 'days' };
    if (u === 'd' || u === 'w') return n === 0 ? { kind: 'report' } : { kind: 'offset', n: u === 'w' ? n * 7 : n, unit: 'days' };
    return { kind: 'offset', n: n, unit: u === 'y' ? 'years' : 'months' };
  }
  /** spec -> { start, end } (règles de contrat). OFF : une seule date (start). */
  function toRules(spec) {
    if (spec.kind === 'fixed') return { start: { kind: 'fixed', date: spec.fixedStart }, end: spec.perf ? { kind: 'fixed', date: spec.fixedEnd } : null };
    if (spec.preset === 'latest' && !spec.perf) return { start: { kind: 'latest' }, end: null };
    return { start: ruleOf(spec.startN, spec.startU), end: spec.perf ? ruleOf(spec.endN, spec.endU) : null };
  }
  /** Règles de contrat -> spec d'interface (relecture après F5 / réouverture). Les raccourcis sont reconnus, sinon « Personnalisé ». */
  function fromRules(start, end, perf, threshold) {
    var s = defaultSpec(); s.perf = !!perf; s.threshold = Number.isInteger(threshold) ? threshold : 7;
    function rel(r) {
      if (!r) return null;
      if (r.kind === 'report') return { n: 0, u: 'd' };
      if (r.kind === 'ytd') return { n: 0, u: 'ytd' };
      if (r.kind === 'offset') return { n: r.n, u: r.unit === 'days' ? 'd' : r.unit === 'years' ? 'y' : 'm' };
      return null;
    }
    if (start && start.kind === 'fixed') {
      s.kind = 'fixed'; s.fixedStart = start.date; s.fixedEnd = perf && end && end.kind === 'fixed' ? end.date : start.date; s.preset = 'custom'; return s;
    }
    if (start && start.kind === 'latest') { s.preset = 'latest'; s.startN = 0; s.startU = 'd'; return s; }
    var a = rel(start), b = rel(end);
    if (a) { s.startN = a.n; s.startU = a.u; }
    if (b) { s.endN = b.n; s.endU = b.u; }
    var hit = PRESETS.filter(function (p) { return p[0] !== 'custom' && p[0] !== 'latest' && p[2] === s.startN && p[3] === s.startU && (!perf || (s.endN === 0 && s.endU === 'd')); })[0];
    s.preset = hit ? hit[0] : 'custom';
    return s;
  }
  /** Bornes [début, fin] (dates ISO demandées) d'une spec, depuis la date du jour à Paris ; erreur éventuelle. */
  function bounds(spec, reporting) {
    var r = toRules(spec), a = TD.requestedDate(r.start, reporting), b = r.end ? TD.requestedDate(r.end, reporting) : a;
    return { a: a.date || null, b: b.date || null, error: a.error || b.error || null, rules: r };
  }
  function checkSpec(spec) {
    if (!Number.isInteger(spec.threshold) || spec.threshold < 0 || spec.threshold > MAX_THRESHOLD) return 'Seuil de fraîcheur hors limites (0 à ' + MAX_THRESHOLD + ' jours).';
    if (spec.kind === 'rolling') {
      var chk = [[spec.startN, spec.startU]].concat(spec.perf ? [[spec.endN, spec.endU]] : []);
      for (var i = 0; i < chk.length; i++) { if (chk[i][1] !== 'ytd' && (!Number.isInteger(chk[i][0]) || chk[i][0] < 0 || chk[i][0] > 36500)) return 'Recul : entier de 0 à 36500 attendu.'; }
    }
    return null;
  }
  function prior(points, t) {
    var lo = 0, hi = points.length;
    while (lo < hi) { var m = (lo + hi) >> 1; if (points[m].date <= t) lo = m + 1; else hi = m; }
    return lo ? points[lo - 1] : null;
  }

  /**
   * Évalue une spec sur les points DataLoader d'UNE source.
   * @returns {a,b,first,last,errors,notes,value,perf,rules,anchor,observation,performance} ; value === null si une erreur bloque.
   * Protections mathématiques seulement : dénominateur nul, donnée absente, valeur non finie, fraîcheur, futur. Aucune qualification de série.
   */
  function evaluate(spec, rawPoints, ctx) {
    var c = ctx || {}, out = { a: null, b: null, first: null, last: null, errors: [], notes: [], value: null, perf: !!spec.perf, rules: null };
    var bad = checkSpec(spec), bd = bounds(spec, c.reporting), t = TD.anchorToday(c.reporting);
    out.rules = bd.rules; out.a = bd.a; out.b = bd.b; out.anchor = t;
    if (bad) out.errors.push(bad);
    if (bd.error) out.errors.push(bd.error);
    var latest = spec.preset === 'latest' && !spec.perf && spec.kind === 'rolling';
    if (!out.errors.length && !(bd.a && bd.b && bd.a <= bd.b && bd.b <= t && bd.a >= '1900-01-01')) out.errors.push('Dates invalides : choisissez des dates ordonnées, sans date future.');
    if (out.errors.length) return out;
    var pts = TD.normalizePoints(rawPoints), truncated = Array.isArray(rawPoints) && rawPoints.length >= TD.POINTS_LIMIT;
    var opts = { frequency: c.frequency, maxGap: spec.threshold, unbounded: latest, truncated: truncated, flexible: !!c.flexible };
    var first, last;
    if (latest) {
      var l = prior(pts, t);
      first = l ? TD.observe(pts, l.date, opts) : { error: 'Aucune observation pour cette série dans le DataLoader.' };
      if (l) { out.a = out.b = l.date; }
      last = first;
    } else { first = TD.observe(pts, bd.a, opts); last = spec.perf ? TD.observe(pts, bd.b, opts) : first; }
    [[first, spec.perf ? 'Début' : 'Date demandée'], [last, 'Fin']].forEach(function (x, i) {
      if (i === 1 && !spec.perf) return;
      if (x[0].error) out.errors.push(x[1] + ' : ' + x[0].error);
      else if (x[0].gapDays > 0) out.notes.push(x[1] + ' : donnée antérieure de ' + x[0].gapDays + ' j.');
      if (!x[0].error && x[0].confirmable) (out.confirmations = out.confirmations || []).push({ bound: x[1], requested: x[0].requested, observed: x[0].observed, gapDays: x[0].gapDays, threshold: x[0].threshold });
    });
    if (latest && !first.error && diff(first.observed, t) > TD.tolerance(c.frequency)) out.notes.push('Dernière donnée ancienne : ' + diff(first.observed, t) + ' j avant aujourd’hui.');
    out.first = first.error ? null : first; out.last = last.error ? null : last;
    if (spec.perf && out.first && out.last) {
      if (out.first.observed >= out.last.observed) out.errors.push('Deux dates de données distinctes et chronologiques sont nécessaires.');
      else if (out.first.value === 0) out.errors.push('Valeur initiale nulle : variation indéfinie.');
      else { var f = out.last.value / out.first.value - 1; if (!Number.isFinite(f)) out.errors.push('Résultat non fini.'); else out.value = f; }
    } else if (!spec.perf && out.first) out.value = out.first.value;
    if (out.errors.length) out.value = null;
    // Observations traçables (date demandée / date réellement utilisée) et descripteur de performance enregistrable (contrat level-return-2)
    if (out.value !== null) {
      var end = spec.perf ? out.last : out.first;
      out.observation = { requested: end.requested, observed: end.observed };
      if (spec.perf) {
        out.performance = { version: 'level-return-2', startRule: bd.rules.start,
          source: c.source || { kind: 'price_level', currency: 'UNKNOWN', distributions: 'unknown', sameSeries: true },
          maxAgeDays: spec.threshold, anchor: t,
          start: { requested: out.first.requested, observed: out.first.observed, value: out.first.value },
          end: { requested: out.last.requested, observed: out.last.observed, value: out.last.value } };
      }
    }
    return out;
  }

  /* --- Disponibilité réelle (frise) : deux états + hors historique ---------------------------------------------------------------
     « Disponible » : une demande à cette date aboutirait (dernière observation ≤ date, écart ≤ seuil de fraîcheur) ; « Manquant » : elle échouerait ;
     « Hors historique » : avant la première observation. Aucun calendrier de marché, aucune hypothèse sur les week-ends ; la fréquence réelle est respectée
     (une série mensuelle n'a pas ses jours intermédiaires « manquants » tant que le seuil de fraîcheur les couvre). */
  function availabilityOf(points, t, threshold) {
    if (!points.length || t < points[0].date) return 'outside';
    var p = prior(points, t);
    return p && diff(p.date, t) <= threshold ? 'available' : 'missing';
  }
  function bins(lo, hi) {
    var n = diff(lo, hi) + 1, out = [], t = lo, i;
    if (n <= 30) { for (i = 0; i < n; i++) out.push([addDays(lo, i), addDays(lo, i)]); return out; }
    function endOf(d) {
      var y = +d.slice(0, 4), m = +d.slice(5, 7) - 1;
      if (n <= 150) return addDays(d, 6);
      if (n <= 1100) return new Date(Date.UTC(y, m + 1, 0)).toISOString().slice(0, 10);
      if (n <= 2200) return new Date(Date.UTC(y, Math.floor(m / 3) * 3 + 3, 0)).toISOString().slice(0, 10);
      return new Date(Date.UTC(y + 1, 0, 0)).toISOString().slice(0, 10);
    }
    while (t <= hi) { var e = endOf(t); if (e > hi) e = hi; out.push([t, e]); t = addDays(e, 1); }
    return out;
  }
  /** Fenêtre de la frise (adaptée à la période) : { lo, hi } ISO. */
  function domain(spec, ev, points, full) {
    var t = today(), a = ev.a || addDays(t, -5), b = ev.b || t, lo, hi;
    if (full) { lo = points.length && points[0].date < a ? points[0].date : a; hi = t; }
    else if (spec.perf) { var pad = Math.max(1, Math.ceil(diff(a, b) * 0.035)); lo = addDays(a, -pad); hi = addDays(b, pad) > t ? t : addDays(b, pad); }
    else { var w = ['1y', '2y', '3y', '5y', '10y'].indexOf(spec.preset) >= 0 ? 45 : 7; lo = addDays(a, -w); hi = addDays(a, w) > t ? t : addDays(a, w); }
    if (diff(lo, hi) < 3) lo = addDays(hi, -3);
    if (lo < '1900-01-01') lo = '1900-01-01';
    if (diff(lo, hi) > 36525 * 2) lo = addDays(hi, -36525 * 2);
    return { lo: lo, hi: hi };
  }
  /** Segments agrégés de la frise : comptes exacts par état et dernier point réel (l'agrégation est purement visuelle). */
  function segments(points, lo, hi, threshold) {
    return bins(lo, hi).map(function (b) {
      var counts = { available: 0, missing: 0, outside: 0 }, last = null;
      for (var t = b[0]; t <= b[1]; t = addDays(t, 1)) counts[availabilityOf(points, t, threshold)]++;
      var p = prior(points, b[1]); if (p && p.date >= b[0]) last = p;
      return { s: b[0], e: b[1], counts: counts, last: last };
    });
  }

  /* --- Réglage commun / individuel (TABLEAUX uniquement) -------------------------------------------------------------------------- */
  function resolveFor(state, id) { return state.overrides[id] || state.common; }
  /** Enregistre le brouillon dans la portée choisie : 'all' = réglage commun, sinon individuel (supprimé s'il redevient identique au commun). */
  function commit(state, scope, draft) {
    if (scope === 'all') state.common = draft;
    else if (JSON.stringify(draft) === JSON.stringify(state.common)) delete state.overrides[scope];
    else state.overrides[scope] = draft;
  }
  function inherit(state, id) { delete state.overrides[id]; }


  /* --- P10-25 : période et fréquence d'une SÉRIE DE GRAPHIQUE (POC n°20), mêmes composants que les tableaux ------------------------------
     Contrat (arbitrage du 23/11) : dateRule = début (offset n ≥ 1 / ytd / fixed) + fin fixe `reference` OU fin relative `end` ; binding.frequency.
     Variable : les deux bornes reculent depuis aujourd'hui à Paris ; YTD = depuis le 1er janvier de l'année de fin (affichage, aucun calcul de performance).
     Fixe : deux dates conservées à l'identique. Points = TD.periodPoints (fin soumise au seuil d'ancienneté de la série) + fréquence TD.samplePoints. */
  /* P12-16 : fréquence IMPLICITE d'une série NEUVE = « source » (toutes les observations réelles de la période, à la fréquence de la source ; jamais d'interpolation
     ni de point inventé). Avant, le défaut « monthly » réduisait un historique quotidien à ~12 points (YTD) ou ~36 points (3 ans). Une fréquence CHOISIE
     (hebdomadaire, mensuelle…) reste respectée à l'identique ; une liaison existante sans fréquence enregistrée garde sa réduction mensuelle (chartSpec/evaluateChart). */
  var DEFAULT_CHART_FREQ = 'source';
  function defaultChartSpec() { return { perf: true, kind: 'rolling', preset: '5y', startN: 5, startU: 'y', endN: 0, endU: 'd', fixedStart: '', fixedEnd: '', threshold: 7, freq: DEFAULT_CHART_FREQ }; }
  function unitOf(u) { return u === 'y' ? 'years' : u === 'm' ? 'months' : 'days'; }
  function chartRule(spec) {
    var rule;
    if (spec.kind === 'fixed') rule = { kind: 'fixed', date: spec.fixedStart, reference: spec.fixedEnd };
    else {
      rule = spec.startU === 'ytd' ? { kind: 'ytd' } : { kind: 'offset', n: spec.startU === 'w' && Number.isInteger(spec.startN) ? spec.startN * 7 : spec.startN, unit: unitOf(spec.startU) };
      if (Number.isInteger(spec.endN) && spec.endN > 0) rule.end = { kind: 'offset', n: spec.endU === 'w' ? spec.endN * 7 : spec.endN, unit: unitOf(spec.endU) };
      else if (!(spec.endN === 0)) rule.end = { kind: 'offset', n: spec.endN, unit: unitOf(spec.endU) };   // saisie invalide : refusée par TD.periodError
    }
    return { rule: rule, frequency: TD.SAMPLINGS.indexOf(spec.freq) >= 0 ? spec.freq : DEFAULT_CHART_FREQ };
  }
  function relOf(r) { return r.unit === 'days' ? { n: r.n, u: 'd' } : r.unit === 'years' ? { n: r.n, u: 'y' } : { n: r.n, u: 'm' }; }
  /** Règle enregistrée -> réglage d'interface. Ancienne période à début relatif et fin FIXE (P9-07) : affichée en dates fixes (le panneau la conserve telle quelle tant qu'elle n'est pas modifiée). */
  function chartSpec(rule, frequency) {
    var s = defaultChartSpec();
    s.freq = TD.SAMPLINGS.indexOf(frequency) >= 0 ? frequency : rule ? 'monthly' : DEFAULT_CHART_FREQ;   // P12-16 : liaison existante SANS fréquence = réduction mensuelle historique (P9-07), affichée telle quelle
    if (!rule) return s;
    if (rule.kind === 'fixed' || typeof rule.reference === 'string') {
      var per = TD.chartPeriod(rule, null, { ytdJan1: !!frequency });
      s.kind = 'fixed'; s.preset = 'custom'; s.fixedStart = rule.kind === 'fixed' ? rule.date : per.start || ''; s.fixedEnd = typeof rule.reference === 'string' ? rule.reference : TD.parisToday();
      return s;
    }
    if (rule.kind === 'ytd') { s.startN = 0; s.startU = 'ytd'; } else { var a = relOf(rule); s.startN = a.n; s.startU = a.u; }
    if (rule.end) { var b = relOf(rule.end); s.endN = b.n; s.endU = b.u; }
    var hit = PRESETS.filter(function (p) { return ['custom', 'latest', 'today'].indexOf(p[0]) < 0 && p[2] === s.startN && p[3] === s.startU && s.endN === 0; })[0];
    s.preset = hit ? hit[0] : 'custom';
    return s;
  }
  function chartBounds(spec) {
    var cr = chartRule(spec), per = TD.chartPeriod(cr.rule, null, { ytdJan1: true });
    return { a: per.start || null, b: per.end || null, error: per.error || null, rules: cr.rule, frequency: cr.frequency };
  }
  /**
   * Évalue une série de graphique. ctx : { frequency (observations de la source), keep: { rule, frequency } (réglage enregistré NON modifié : conventions
   * historiques conservées, y compris YTD au 31/12 N−1 et réduction mensuelle sans fréquence enregistrée) }.
   * @returns { a, b, rule, frequency, raw (observations réelles de la période), points (retenues), first, last, errors, notes, value (nb de points) | null }
   */
  function evaluateChart(spec, rawPoints, ctx) {
    var c = ctx || {}, keep = c.keep || null, cr = keep ? { rule: keep.rule, frequency: keep.frequency } : chartRule(spec);
    var out = { a: null, b: null, rule: cr.rule, frequency: cr.frequency || null, raw: [], points: [], first: null, last: null, errors: [], notes: [], value: null };
    var per = c.period || TD.chartPeriod(cr.rule, null, { ytdJan1: !keep || !!keep.frequency });
    if (per.error) { out.errors.push(per.error); return out; }
    out.a = per.start; out.b = per.end;
    if (per.start > per.end) { out.errors.push('Dates invalides.'); return out; }
    var all = TD.normalizePoints(rawPoints).filter(function (p) { return typeof p.value === 'number' && Number.isFinite(p.value); });
    var w = TD.periodPoints(rawPoints, per, { frequency: c.frequency, sampling: cr.frequency || 'monthly', flexible: !!c.flexible });
    if (w.error) { out.errors.push(w.error); return out; }
    out.raw = all.filter(function (p) { return p.date >= per.start && p.date <= per.end; });
    out.points = w.points;
    out.first = out.raw.length ? { observed: out.raw[0].date, value: out.raw[0].value } : null;
    out.last = out.raw.length ? { observed: out.raw[out.raw.length - 1].date, value: out.raw[out.raw.length - 1].value } : null;
    if (all.length && per.start < all[0].date) out.notes.push('Début : historique partiel (première donnée au ' + TD.frDate(all[0].date) + ').');
    if (all.length && per.end > all[all.length - 1].date) out.notes.push('Fin : dernière donnée au ' + TD.frDate(all[all.length - 1].date) + '.');
    var lo = all.length && all[0].date > per.start ? all[0].date : per.start, hi = per.end, thr = TD.tolerance(c.frequency), missing = 0;
    if (diff(lo, hi) <= 36525) for (var t = lo; t <= hi; t = addDays(t, 1)) if (availabilityOf(all, t, thr) === 'missing') missing++;
    if (missing) out.notes.push(missing + ' jour(s) de données manquantes.');
    if (w.warning && !w.confirmable) out.notes.push(w.warning);
    if (w.confirmable) out.confirmations = [{ bound: 'Fin', requested: per.end, observed: w.observed, gapDays: w.gapDays, threshold: w.threshold }];
    out.value = out.points.length;
    return out;
  }

  /** Empreinte des observations confirmables : une confirmation ne couvre pas une autre source, une autre période ni d'autres points. */
  function partialStamp(entries) {
    // P10.5-13 correctif B : source, cible, nature, règles complètes (spec), ancre, bornes demandées / effectives / valeurs,
    // performance et points réellement utilisés (date, X, Y, valeur) : toute modification matérielle change l'empreinte.
    function bd(b) { return b ? [b.requested || null, b.observed || null, b.value != null ? b.value : null] : null; }
    return JSON.stringify((entries || []).map(function (e) {
      var ev = e.ev || {}, pts = ev.points || [], spec = e.spec || null;
      return [e.key || '', e.seriesId || '', e.kind || null, spec, ev.a || null, ev.b || null, ev.value,
        bd(ev.first), bd(ev.last), ev.observation || null, ev.performance || null,
        (ev.confirmations || []).map(function (c) { return [c.bound, c.requested, c.observed, c.gapDays, c.threshold]; }),
        pts.map(function (p) { return [p.date != null ? p.date : null, p.x != null ? p.x : null, p.y != null ? p.y : null, p.value != null ? p.value : null]; })];
    }));
  }
  /** P10.5-13 : performance enregistrable après confirmation humaine — copie EXACTE de ce qui a été accepté (série,
      règles, ancre, bornes) ; le serveur la refuse dès qu'un élément diffère (jamais un simple booléen). */
  function withConfirmation(perf, seriesId, dateRule) {
    var p = clone(perf), er = dateRule ? clone(dateRule) : null;
    if (er) delete er.reference;
    p.confirmation = { kind: 'human-stale-observations', seriesId: seriesId, startRule: clone(perf.startRule), endRule: er,
      anchor: perf.anchor, start: clone(perf.start), end: clone(perf.end) };
    return p;
  }
  /** Un seul récapitulatif pour toutes les cellules ou séries confirmables. */
  function partialSummary(entries) {
    var lines = [], chart = false, perf = false, contractBlock = false;
    (entries || []).forEach(function (e) {
      var ev = e.ev || {}, spec = e.spec || {};
      (ev.confirmations || []).forEach(function (c) {
        var period = spec.preset && spec.preset !== 'custom' && spec.preset !== 'all' ? String(spec.preset).toUpperCase()
          : (ev.a && ev.b && ev.a !== ev.b ? TD.frDate(ev.a) + ' → ' + TD.frDate(ev.b) : TD.frDate(c.requested));
        lines.push({ name: e.name || 'Série', period: period, bound: c.bound, requested: c.requested, observed: c.observed, gapDays: c.gapDays });
        if (ev.points) chart = true;
        if (ev.perf || ev.performance) perf = true;
        if ((ev.perf || ev.performance) && c.gapDays > c.threshold) contractBlock = true;
      });
    });
    var explanation = chart
      ? 'Le graphique s’arrête à la dernière observation disponible.'
      : perf
      ? 'La performance sera calculée sur les observations effectives. Les dates demandées restent distinctes des dates utilisées.'
      : 'La valeur utilisée est celle de l’observation antérieure réelle. Elle n’est pas présentée comme provenant de la date demandée.';
    if (chart && perf) explanation = 'Les liaisons utiliseront uniquement les observations réelles. Les dates demandées restent distinctes des dates effectives.';
    return { lines: lines, explanation: explanation, contractBlock: contractBlock };
  }

  /* --- P12-25 : couverture « X/Y » de l'historique sur la période choisie --------------------------------------------------------
     Purement INFORMATIF : aucune valeur, aucun seuil ni aucun calcul existant n'est modifié.
     Y (observations attendues) ne s'appuie que sur ce qui est CONNU, jamais sur une hypothèse de marché :
     - fréquence native hebdomadaire / mensuelle / trimestrielle / semestrielle / annuelle : périodes calendaires ENTIÈREMENT comprises dans la
       fenêtre (semaine lundi-dimanche, mois, trimestre, semestre, année) ; X = périodes contenant au moins une observation (X <= Y toujours) ;
     - fréquence quotidienne : calendrier de cotation (opts.calendarDates) ; à défaut, 252 séances/an ESTIMÉES pour les seules actions ;
       X = dates du calendrier ayant une observation exactement à cette date. Sans calendrier, week-ends et jours fériés ne peuvent pas être
       distingués d'un vrai manque : l'indicateur est « indisponible » (jamais une estimation trompeuse) ;
     - fréquence irrégulière / inconnue, historique tronqué, aucune observation, fenêtre sans période entière : « indisponible ».
     Une observation n'est « disponible » que si sa valeur est un nombre fini (0 compris). L'historique de référence commence à la
     première observation valide de tout l'historique connu. La fin est plafonnée à aujourd'hui. */
  var BUCKET_MONTHS = { monthly: 1, quarterly: 3, semiannual: 6, annual: 12 };
  function bucketOf(frequency, iso) {
    var d = TD.parseDay(iso), y = d.getUTCFullYear(), m = d.getUTCMonth();
    if (frequency === 'weekly') { var start = addDays(iso, -((d.getUTCDay() + 6) % 7)); return [start, addDays(start, 6)]; }
    var len = BUCKET_MONTHS[frequency], m0 = Math.floor(m / len) * len;
    var pad = function (n) { return (n < 10 ? '0' : '') + n; };
    return [y + '-' + pad(m0 + 1) + '-01', new Date(Date.UTC(y, m0 + len, 0)).toISOString().slice(0, 10)];
  }
  var SESSIONS_PER_YEAR = 252;
  /** Nature « action » établie par le catalogue : univers étiqueté « actions » seulement (jamais déduite du nom ou du ticker). */
  function isEquity(info) { var l = info && info.universeLabels; return Array.isArray(l) && l.length === 1 && l[0] === 'actions'; }
  function coverage(rawPoints, a, b, opts) {
    var o = opts || {}, unavailable = function (reason) { return { state: 'unavailable', reason: reason }; };
    if (!TD.parseDay(a) || !TD.parseDay(b) || a > b) return unavailable('Période invalide.');
    var loaded = TD.normalizePoints(rawPoints), pts = loaded.filter(function (p) { return Number.isFinite(p.value); });
    if (!pts.length) return unavailable('Aucune observation chargée pour cette série.');
    if (o.truncated && a < loaded[0].date) return unavailable('Historique tronqué : le début de la période n’est pas entièrement chargé.');
    // l'historique de référence commence à la première observation valide de TOUT l'historique connu (pas de la seule période)
    var first = pts[0].date, hi = b > today() ? today() : b, lo = a;
    if (hi < first || lo > hi) return unavailable('Période hors de l’historique disponible.');
    var from = lo > first ? lo : first;
    var seen = {}; pts.forEach(function (p) { seen[p.date] = true; });
    if (Array.isArray(o.calendarDates) && o.calendarDates.length) {
      if (!o.calendarDates.every(function (d) { return TD.parseDay(d); })) return unavailable('Calendrier de cotation illisible.');
      var days = o.calendarDates.filter(function (d, i) { return d >= from && d <= hi && o.calendarDates.indexOf(d) === i; });
      var have = days.filter(function (d) { return seen[d]; }).length;
      return days.length ? { state: 'ok', have: have, expected: days.length, basis: 'calendar' } : unavailable('Le calendrier de cotation ne contient aucune date dans la période.');
    }
    if (o.frequency === 'daily' && o.equity === true) {   // action sans calendrier : ESTIMATION assumée, jamais des séances exactes
      var observed = pts.filter(function (p) { return p.date >= from && p.date <= hi; }).length;
      var estimate = Math.round(SESSIONS_PER_YEAR * (diff(from, hi) + 1) / 365.25);
      return estimate ? { state: 'ok', have: observed, expected: estimate, basis: 'estimate252' } : unavailable('Période trop courte pour estimer un nombre de séances.');
    }
    if (!(o.frequency === 'weekly' || BUCKET_MONTHS[o.frequency])) {
      return unavailable(o.frequency === 'daily'
        ? 'Calendrier de cotation indisponible : week-ends et jours fériés ne peuvent pas être distingués d’une donnée manquante.'
        : 'Fréquence d’observation irrégulière ou inconnue : nombre d’observations attendu non défini.');
    }
    var have2 = 0, expected2 = 0, cursor = lo, k = 0, b0, withData;
    while (cursor <= hi && k++ < 5000) {
      b0 = bucketOf(o.frequency, cursor);
      if (b0[0] >= lo && b0[1] <= hi && b0[1] >= first) {   // période entière dans la fenêtre, depuis le début de l'historique
        expected2++;
        withData = pts.some(function (p) { return p.date >= b0[0] && p.date <= b0[1]; });
        if (withData) have2++;
      }
      cursor = addDays(b0[1], 1);
    }
    return expected2 ? { state: 'ok', have: have2, expected: expected2, basis: 'periods' } : unavailable('La période ne contient aucune ' + (o.frequency === 'weekly' ? 'semaine' : 'période d’observation') + ' entière.');
  }

  DM.dateSelection = { PRESETS: PRESETS, preset: preset, defaultSpec: defaultSpec, toRules: toRules, fromRules: fromRules, bounds: bounds, evaluate: evaluate, checkSpec: checkSpec,
    partialStamp: partialStamp, partialSummary: partialSummary, withConfirmation: withConfirmation,
    availabilityOf: availabilityOf, bins: bins, domain: domain, segments: segments, resolveFor: resolveFor, commit: commit, inherit: inherit,
    addDays: addDays, diff: diff, clone: clone, coverage: coverage, isEquity: isEquity, MAX_THRESHOLD: MAX_THRESHOLD,
    defaultChartSpec: defaultChartSpec, chartRule: chartRule, chartSpec: chartSpec, chartBounds: chartBounds, evaluateChart: evaluateChart };
})(window.DeckMaker = window.DeckMaker || {});
