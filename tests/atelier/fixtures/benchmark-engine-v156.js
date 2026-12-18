/* =============================================================================
   TRAME — PHASE 11 (P11-36) : BENCHMARK SYNTHÉTIQUE — MOTEUR FINANCIER
   -----------------------------------------------------------------------------
   Module PUR (aucun DOM, aucune lecture réseau) : reçoit la configuration enregistrée (content.benchmark) et les historiques
   des séries déjà lus, renvoie la performance cumulée. Sert à l'aperçu de la fenêtre, à l'insertion et au recalcul.
   Publie : DeckMaker.benchmark = { CONTRACT, REBALANCE, CURRENCIES, NATURES, PERIODS, validate, compute, resolvePeriod,
            presetRange, requiredSeries, pairKey, toPoints, nature, ... }

   Conventions validées (cadrage P11-36, D1 à D10 + précisions) :
   - Jamais de moyenne pondérée de prix : valeur du portefeuille synthétique = Σ positions ; chaque position évolue du
     rendement de son composant CONVERTI dans la devise de référence ; la dérive des poids intègre donc les performances
     converties. Quotidien : r = Σ w·r ; autres fréquences : dérive réelle entre deux rebalancements.
   - Rendement simple du champ de niveau choisi ; dividendes jamais reconstitués. La nature (prix / total) n'est jamais
     déduite du champ (PX_LAST peut être un indice Total Return) : déclarée par l'utilisateur, sinon « non renseignée ».
   - Change : (1+r_local)·FX(t)/FX(t−1) − 1, non couvert, FX = devise de référence par unité de devise locale (sens
     inversable). Série FX choisie par l'utilisateur ; aucune série inventée ; observation FX la dernière ≤ date (jamais future).
   - Calendrier de calcul = union des dates observées des composants ; composant sans observation : dernier niveau
     reporté (rendement nul), jamais d'interpolation ni de retour en arrière. Séquence ≤ CLOSURE_MAX_BD dates = fermeture
     probable ; plus longue = observations manquantes ; > GAP_TOLERANCE_BD = état « partiel ».
   - Base = dernier niveau observé ≤ date de début (as-of) ; poids cibles investis à cette clôture. Rebalancement : à la
     clôture de la dernière date de chaque mois / trimestre / année civils (frontières du CALENDRIER civil, jamais décidées par
     les données) ; aucune observation postérieure à une date n'entre dans la valeur à cette date.
   - Période : tous les composants, le FX et la comparaison doivent couvrir le début ; « Max » = historique commun réellement
     disponible. Aucune renormalisation silencieuse des poids. Aucun coût de transaction, aucun frais.
   - État « ok » seulement si toutes les séries sont fraîches (seuil d'ancienneté par série) ; sinon « partial ».
   ========================================================================== */
(function (DM) {
  'use strict';

  var CONTRACT = 'trame-benchmark-1';
  var REBALANCE = ['daily', 'monthly', 'quarterly', 'yearly', 'none'];
  var REBALANCE_LABELS = { daily: 'Quotidien', monthly: 'Mensuel', quarterly: 'Trimestriel', yearly: 'Annuel', none: 'Sans rebalancement' };
  var CURRENCIES = ['EUR', 'USD', 'GBP', 'CHF', 'JPY', 'CAD', 'AUD', 'SEK', 'NOK', 'DKK'];
  var NATURES = ['price', 'total', 'unknown'];
  var NATURE_LABELS = { price: 'Prix', total: 'Rendement total', unknown: 'Non renseignée' };
  var PERIODS = ['ytd', '1y', '3y', '5y', 'max', 'custom'];
  var PERIOD_LABELS = { ytd: 'YTD', '1y': '1 an', '3y': '3 ans', '5y': '5 ans', max: 'Max', custom: 'Personnalisée' };
  var CLOSURE_MAX_BD = 2;      // jusqu'à 2 dates consécutives sans observation : fermeture de marché probable (férié, pont)
  var GAP_TOLERANCE_BD = 5;    // au-delà : observations manquantes, état partiel
  var DEFAULT_FRESH_DAYS = 7;  // ancienneté tolérée (jours calendaires) quand aucune tolérance de série n'est fournie
  var EPS = 1e-7;
  var ISO = /^(19|20|21)\d{2}-\d{2}-\d{2}$/;
  var MAX_COMPONENTS = 12;

  /* --- Dates (UTC midi) ------------------------------------------------------------------------------ */
  function parse(v) {
    if (typeof v !== 'string' || !ISO.test(v)) return null;
    var d = new Date(v + 'T12:00:00Z');
    return Number.isFinite(d.getTime()) && d.toISOString().slice(0, 10) === v ? d : null;
  }
  function iso(d) { return d.toISOString().slice(0, 10); }
  function daysBetween(a, b) { return Math.round((parse(b) - parse(a)) / 86400000); }
  function shiftYears(day, n) {
    var d = parse(day), y = d.getUTCFullYear() - n, m = d.getUTCMonth(), last = new Date(Date.UTC(y, m + 1, 0, 12)).getUTCDate();
    return iso(new Date(Date.UTC(y, m, Math.min(d.getUTCDate(), last), 12)));
  }
  function frDate(v) { return typeof v === 'string' && v.length >= 10 ? v.slice(8, 10) + '/' + v.slice(5, 7) + '/' + v.slice(0, 4) : '—'; }
  function periodKey(day, mode) {
    return mode === 'monthly' ? day.slice(0, 7) : mode === 'quarterly' ? day.slice(0, 4) + 'Q' + Math.floor((Number(day.slice(5, 7)) - 1) / 3) : day.slice(0, 4);
  }

  /** Dates demandées d'un raccourci : YTD = 31/12 N−1 ; 1/3/5 ans = date du jour décalée ; max : début inconnu (historique commun). */
  function presetRange(kind, pit) {
    if (!parse(pit)) return { error: 'Date du jour (Paris) indisponible.' };
    if (kind === 'ytd') return { start: (Number(pit.slice(0, 4)) - 1) + '-12-31', end: pit };
    if (kind === '1y' || kind === '3y' || kind === '5y') return { start: shiftYears(pit, Number(kind[0])), end: pit };
    if (kind === 'max') return { start: null, end: pit };
    return { error: 'Période inconnue.' };
  }
  /** Période demandée d'une configuration : relative (suit le PIT) ou personnalisée (dates fixes, indépendantes du PIT). */
  function resolvePeriod(period, pit) {
    if (!period || PERIODS.indexOf(period.kind) === -1) return { error: 'Période invalide.' };
    if (period.kind !== 'custom') return presetRange(period.kind, pit);
    if (!parse(period.start) || !parse(period.end)) return { error: 'Choisissez une date de début et une date de fin valides.' };
    if (period.start >= period.end) return { error: 'La date de début doit précéder la date de fin.' };
    if (parse(pit) && period.end > pit) return { error: 'La date de fin ne peut pas dépasser la date du jour (Paris) : aucune observation future.' };
    return { start: period.start, end: period.end };
  }
  function isRelative(config) { return !!config && !!config.period && config.period.kind !== 'custom'; }

  /* --- Configuration ----------------------------------------------------------------------------------- */
  function pairKey(local, ref) { return local + '/' + ref; }
  function totalWeight(config) { return (config.components || []).reduce(function (a, c) { return a + Number(c.weight); }, 0); }
  function isPlain(o) { return !!o && typeof o === 'object' && !Array.isArray(o); }
  function seriesRef(s) { return isPlain(s) && typeof s.seriesId === 'string' && s.seriesId.split('|').length === 3 && s.seriesId.split('|').every(Boolean); }

  /** { error } ou { ok:true }. Contrôle STRICT de la configuration enregistrée (miroir Python : trame/benchmark.py). */
  function validate(config, opts) {
    var o = opts || {};
    if (!isPlain(config)) return { error: 'Configuration illisible.' };
    if (config.contract !== CONTRACT) return { error: 'Contrat de benchmark inconnu.' };
    if (typeof config.name !== 'string' || !config.name.trim() || config.name.length > 80) return { error: 'Saisissez un nom pour le benchmark (80 caractères au plus).' };
    var comps = config.components;
    if (!Array.isArray(comps) || !comps.length) return { error: 'Ajoutez au moins une série.' };
    if (comps.length > MAX_COMPONENTS) return { error: 'Au plus ' + MAX_COMPONENTS + ' séries.' };
    var seen = {};
    for (var i = 0; i < comps.length; i++) {
      var c = comps[i];
      if (!isPlain(c) || !seriesRef(c)) return { error: 'Série de composant invalide (identifiant univers|ticker|champ attendu).' };
      if (seen[c.seriesId]) return { error: 'Une série ne peut figurer qu’une fois dans la composition.' };
      seen[c.seriesId] = true;
      var w = c.weight;
      if (typeof w !== 'number' || !isFinite(w) || w < 0 || w > 100) return { error: 'Chaque poids doit être compris entre 0 et 100 % (ni vente à découvert, ni levier).' };
      if (CURRENCIES.indexOf(c.currency) === -1) return { error: 'Renseignez la devise de « ' + (o.label ? o.label(c.seriesId) : c.seriesId) + ' ».' };
      if (NATURES.indexOf(c.nature) === -1) return { error: 'Nature de série invalide.' };
    }
    if (Math.abs(totalWeight(config) - 100) > EPS) return { error: 'La somme des pondérations doit être égale à 100 %.' };
    if (REBALANCE.indexOf(config.rebalance) === -1) return { error: 'Fréquence de rebalancement invalide.' };
    if (CURRENCIES.indexOf(config.currency) === -1) return { error: 'Devise de référence invalide.' };
    if (!isPlain(config.period) || PERIODS.indexOf(config.period.kind) === -1) return { error: 'Période invalide.' };
    if (config.period.kind === 'custom' && (!parse(config.period.start) || !parse(config.period.end) || config.period.start >= config.period.end)) {
      return { error: 'Période personnalisée : début et fin valides, début avant fin.' };
    }
    if (config.compare !== null && config.compare !== undefined) {
      var k = config.compare;
      if (!isPlain(k) || !seriesRef(k)) return { error: 'Série de comparaison invalide.' };
      if (CURRENCIES.indexOf(k.currency) === -1) return { error: 'Renseignez la devise de la série de comparaison.' };
      if (NATURES.indexOf(k.nature) === -1) return { error: 'Nature de la série de comparaison invalide.' };
    }
    var needed = {};
    comps.concat(config.compare ? [config.compare] : []).forEach(function (s) { if (s.currency !== config.currency) needed[pairKey(s.currency, config.currency)] = true; });
    var fx = config.fx || {};
    if (!isPlain(fx)) return { error: 'Taux de change illisibles.' };
    for (var p in needed) {
      var f = fx[p];
      if (!isPlain(f) || !seriesRef(f) || ['ref_per_local', 'local_per_ref'].indexOf(f.quote) === -1) return { error: 'Sélectionnez la série de change ' + p.replace('/', ' → ') + '.', fxMissing: p };
    }
    return { ok: true, needed: Object.keys(needed) };
  }

  /** Séries à lire : composants, comparaison et séries de change effectivement nécessaires (sans doublon). */
  function requiredSeries(config) {
    var ids = [];
    function add(id) { if (id && ids.indexOf(id) === -1) ids.push(id); }
    (config.components || []).forEach(function (c) { add(c.seriesId); });
    if (config.compare) add(config.compare.seriesId);
    var fx = config.fx || {};
    (config.components || []).concat(config.compare ? [config.compare] : []).forEach(function (s) {
      var f = fx[pairKey(s.currency, config.currency)];
      if (s.currency !== config.currency && f) add(f.seriesId);
    });
    return ids;
  }

  /** Nature affichée : total / prix si toutes les séries le déclarent ; mixte si déclarées mais différentes ; sinon non vérifiée. */
  function nature(config) {
    var n = (config.components || []).map(function (c) { return c.nature; });
    if (n.some(function (x) { return x === 'unknown'; })) return 'unverified';
    if (n.every(function (x) { return x === 'total'; })) return 'total';
    if (n.every(function (x) { return x === 'price'; })) return 'price';
    return 'mixed';
  }
  var NATURE_RESULT_LABELS = { total: 'Rendement total', price: 'Rendement de prix', mixed: 'Nature mixte (prix et rendement total)', unverified: 'Nature non vérifiée' };

  /* --- Séries -------------------------------------------------------------------------------------------- */
  function normalizeSeries(points) {
    var byDay = {};
    (Array.isArray(points) ? points : []).forEach(function (p) {
      if (p && typeof p.date === 'string' && parse(p.date.slice(0, 10)) && typeof p.value === 'number' && isFinite(p.value)) byDay[p.date.slice(0, 10)] = p.value;
    });
    return Object.keys(byDay).sort().map(function (d) { return { date: d, value: byDay[d] }; });
  }
  function asofIndex(arr, day) {
    var lo = 0, hi = arr.length - 1, found = -1;
    while (lo <= hi) { var mid = (lo + hi) >> 1; if (arr[mid].date <= day) { found = mid; lo = mid + 1; } else hi = mid - 1; }
    return found;
  }

  /* --- Calcul ------------------------------------------------------------------------------------------------- */
  /**
   * @param config content.benchmark
   * @param data   { levels: { [seriesId]: [{date, value}] }, truncated?: { [seriesId]: true } }
   * @param opts   { pit: 'AAAA-MM-JJ' (Paris), fresh?: (seriesId) → jours d'ancienneté tolérés, label?: (seriesId) → libellé }
   * @returns { error, code, ... } | { ok, state, dates, series, compare, perf, compPerf, start, end, ... }
   */
  function compute(config, data, opts) {
    var o = opts || {}, label = function (id) { return o.label ? o.label(id) : id; }, fresh = function (id) { var n = o.fresh ? o.fresh(id) : null; return Number.isFinite(n) && n > 0 ? n : DEFAULT_FRESH_DAYS; };
    var v = validate(config, { label: label });
    if (v.error) return { error: v.error, code: 'config', fxMissing: v.fxMissing };
    var per = resolvePeriod(config.period, o.pit);
    if (per.error) return { error: per.error, code: 'period' };
    var ref = config.currency, comps = config.components, fx = config.fx || {};
    var ids = requiredSeries(config), S = {};
    for (var i = 0; i < ids.length; i++) {
      var arr = normalizeSeries(((data || {}).levels || {})[ids[i]]);
      if (!arr.length) return { error: 'Aucune observation reçue pour « ' + label(ids[i]) + ' ».', code: 'data-missing', seriesId: ids[i] };
      if (arr.some(function (p) { return p.value <= 0; })) return { error: '« ' + label(ids[i]) + ' » contient un niveau nul ou négatif : rendement indéfini.', code: 'bad-level', seriesId: ids[i] };
      S[ids[i]] = arr;
    }
    var firsts = ids.map(function (id) { return S[id][0].date; }), commonStart = firsts.reduce(function (a, b) { return a > b ? a : b; });
    var startReq = per.start === null ? commonStart : per.start;
    for (var j = 0; j < ids.length; j++) {
      if (S[ids[j]][0].date > startReq) {
        return { error: 'L’historique de « ' + label(ids[j]) + ' » débute le ' + frDate(S[ids[j]][0].date) + ', après le début demandé (' + frDate(startReq) + ').' +
          (data && data.truncated && data.truncated[ids[j]] ? ' Historique limité par le DataLoader.' : ''), code: 'coverage', seriesId: ids[j], commonStart: commonStart };
      }
    }
    if (startReq >= per.end) return { error: 'Deux observations au minimum sont nécessaires dans la période.', code: 'few', commonStart: commonStart };
    // calendrier : union des dates des composants ; base = dernière date ≤ début demandé
    var dayset = {};
    comps.forEach(function (c) { S[c.seriesId].forEach(function (p) { if (p.date <= per.end) dayset[p.date] = true; }); });
    var all = Object.keys(dayset).sort(), b = -1;
    if (per.start === null) { for (var q0 = 0; q0 < all.length; q0++) if (all[q0] >= commonStart) { b = q0; break; } }   // Max : première date commune
    else for (var q = 0; q < all.length; q++) if (all[q] <= startReq) b = q; else break;
    if (b < 0) return { error: 'Aucune observation avant la date de début demandée.', code: 'coverage', commonStart: commonStart };
    var dates = all.slice(b);
    for (var j2 = 0; j2 < ids.length; j2++) {   // la base (dernière date du calendrier ≤ début) doit aussi être couverte par le change et la comparaison
      if (S[ids[j2]][0].date > dates[0]) return { error: 'L’historique de « ' + label(ids[j2]) + ' » débute le ' + frDate(S[ids[j2]][0].date) + ', après la date de base (' + frDate(dates[0]) + ').', code: 'coverage', seriesId: ids[j2], commonStart: commonStart };
    }
    if (dates.length < 2) return { error: 'Deux observations au minimum sont nécessaires dans la période.', code: 'few', commonStart: commonStart };
    // niveaux convertis dans la devise de référence, as-of chaque date du calendrier (jamais de valeur postérieure)
    function leg(s) {
      var arrL = S[s.seriesId], f = s.currency === ref ? null : fx[pairKey(s.currency, ref)], arrF = f ? S[f.seriesId] : null, out = [], il = -1, jf = -1;
      for (var t = 0; t < dates.length; t++) {
        while (il + 1 < arrL.length && arrL[il + 1].date <= dates[t]) il++;
        var rate = 1;
        if (arrF) { while (jf + 1 < arrF.length && arrF[jf + 1].date <= dates[t]) jf++; rate = f.quote === 'local_per_ref' ? 1 / arrF[jf].value : arrF[jf].value; }
        out.push(arrL[il].value * rate);
      }
      return out;
    }
    var conv = comps.map(leg), warnings = [], notes = [];
    var holdings = comps.map(function (c) { return Number(c.weight) / 100; }), value = 1, series = [0];
    for (var t = 1; t < dates.length; t++) {
      if (config.rebalance === 'daily' || (config.rebalance !== 'none' && periodKey(dates[t], config.rebalance) !== periodKey(dates[t - 1], config.rebalance))) {
        holdings = comps.map(function (c) { return value * Number(c.weight) / 100; });
      }
      for (var k = 0; k < holdings.length; k++) holdings[k] *= conv[k][t] / conv[k][t - 1];
      value = holdings.reduce(function (a, x) { return a + x; }, 0);
      series.push((value - 1) * 100);
    }
    var compare = null;
    if (config.compare) { var cc = leg(config.compare); compare = cc.map(function (x) { return (x / cc[0] - 1) * 100; }); }
    // diagnostics par composant : fermetures probables / observations manquantes (séquences de dates sans observation)
    var obsOn = {};
    comps.forEach(function (c) { var set = {}; S[c.seriesId].forEach(function (p) { set[p.date] = true; }); obsOn[c.seriesId] = set; });
    var endDay = dates[dates.length - 1], details = comps.map(function (c) {
      var run = 0, closures = 0, missing = 0, maxGap = 0;
      function close(trailing) { if (run) { if (run <= CLOSURE_MAX_BD) closures += run; else { missing += run; } if (run > maxGap && !trailing) maxGap = run; run = 0; } }   // séquence finale : seule la fraîcheur la juge
      for (var t = 1; t < dates.length; t++) { if (obsOn[c.seriesId][dates[t]]) close(false); else run++; }
      close(true);
      var arrC = S[c.seriesId], last = arrC[asofIndex(arrC, per.end)];
      if (maxGap > GAP_TOLERANCE_BD) warnings.push('« ' + label(c.seriesId) + ' » : ' + maxGap + ' dates consécutives sans observation (seuil ' + GAP_TOLERANCE_BD + ') : observations manquantes, dernier niveau reporté.');
      return { seriesId: c.seriesId, currency: c.currency, firstObs: arrC[0].date, lastObs: last.date, lastValue: last.value, closures: closures, missing: missing, maxGapBd: maxGap };
    });
    var others = [];
    ids.forEach(function (id) {
      var arrX = S[id], last = arrX[asofIndex(arrX, per.end)], gap = daysBetween(last.date, per.end), role = comps.some(function (c) { return c.seriesId === id; }) ? 'component' : (config.compare && config.compare.seriesId === id ? 'compare' : 'fx');
      if (role !== 'component') others.push({ seriesId: id, role: role, lastObs: last.date, lastValue: last.value });
      if (gap > fresh(id)) warnings.push('« ' + label(id) + ' » : dernière observation le ' + frDate(last.date) + ', ' + gap + ' jour(s) avant la fin demandée (' + frDate(per.end) + ') ; seuil de fraîcheur ' + fresh(id) + ' jours : benchmark non certifié à jour.');
    });
    if (per.start === null && ids.some(function (id) { return data && data.truncated && data.truncated[id]; })) {
      notes.push('Historique maximal limité par le DataLoader (observations les plus anciennes non chargées pour certaines séries).');
    }
    var res = { ok: true, state: warnings.length ? 'partial' : 'ok', warnings: warnings, notes: notes, dates: dates, series: series, compare: compare,
      perf: series[series.length - 1], compPerf: compare ? compare[compare.length - 1] : null, start: dates[0], end: endDay, requestedStart: startReq, requestedEnd: per.end,
      observations: dates.length, components: details, others: others, nature: nature(config), commonStart: commonStart };
    return res;
  }

  /** Points enregistrés d'une courbe (pourcentage en points, 8 décimales) : { x: AAAA-MM-JJ, y }. */
  function toPoints(dates, values) {
    return dates.map(function (d, i) { return { x: d, y: Math.round(values[i] * 1e8) / 1e8 }; });
  }
  /** Trace enregistrée (content.benchmark.calc) : jamais de donnée brute, seulement dates et derniers niveaux utilisés. */
  function calcRecord(res, pit, at) {
    return { state: res.state, pit: pit, computedAt: at || null, requestedStart: res.requestedStart, requestedEnd: res.requestedEnd, start: res.start, end: res.end,
      observations: res.observations, perf: Math.round(res.perf * 1e8) / 1e8, comparePerf: res.compPerf === null ? null : Math.round(res.compPerf * 1e8) / 1e8,
      warnings: res.warnings.slice(0, 6), components: res.components.map(function (c) { return { seriesId: c.seriesId, lastObs: c.lastObs, lastValue: c.lastValue }; }),
      others: res.others.map(function (c) { return { seriesId: c.seriesId, role: c.role, lastObs: c.lastObs, lastValue: c.lastValue }; }) };
  }
  var TOP_KEYS = ['contract', 'name', 'components', 'rebalance', 'currency', 'period', 'compare', 'fx', 'calc'];
  function onlyKeys(o, keys) { return Object.keys(o).every(function (k) { return keys.indexOf(k) !== -1; }); }
  /** Contrôle STRICT d'une configuration ENREGISTRÉE (clés connues, trace du calcul) ; miroir Python : trame/benchmark.py. */
  function validateStored(config) {
    var v = validate(config);
    if (v.error) return v;
    if (!onlyKeys(config, TOP_KEYS)) return { error: 'Clé inconnue dans le benchmark.' };
    if (!config.components.every(function (c) { return onlyKeys(c, ['seriesId', 'weight', 'currency', 'nature']); })) return { error: 'Clé inconnue dans un composant.' };
    if (config.compare && !onlyKeys(config.compare, ['seriesId', 'currency', 'nature'])) return { error: 'Clé inconnue dans la comparaison.' };
    if (!onlyKeys(config.period, ['kind', 'start', 'end'])) return { error: 'Clé inconnue dans la période.' };
    var c = config.calc;
    if (c === null || c === undefined) return { ok: true };
    if (!isPlain(c) || ['ok', 'partial'].indexOf(c.state) === -1 || !parse(c.pit) || !parse(c.start) || !parse(c.end) || !parse(c.requestedStart) || !parse(c.requestedEnd) ||
        !Number.isInteger(c.observations) || c.observations < 2 || typeof c.perf !== 'number' || !isFinite(c.perf) || !Array.isArray(c.components) || !Array.isArray(c.warnings)) return { error: 'Trace du dernier calcul invalide.' };
    return { ok: true };
  }
  /** État d'automatisation d'un benchmark (miroir Python : trame/benchmark.py:etat). Jamais « à jour » si le calcul est partiel ; une période fixe
      ne masque jamais une erreur ou un calcul partiel. runtime : état de session { kind: 'error', message }. */
  function statusOf(config, today, runtime) {
    if (runtime && runtime.kind === 'error') return { key: 'erreur', label: 'Échec d’actualisation', message: runtime.message };
    var calc = config && config.calc;
    if (!calc) return { key: 'jamais', label: 'Jamais calculé', message: 'Aucun calcul enregistré.' };
    if (calc.state !== 'ok') return { key: 'partielle', label: 'Partiel : non certifié à jour', message: (calc.warnings || [])[0] || 'Séries incomplètes ou anciennes.' };
    if (isRelative(config)) {
      return calc.pit === today ? { key: 'a_jour', label: 'À jour au ' + frDate(today), message: 'Calculé à la date de référence du jour (Paris), séries fraîches.' }
        : { key: 'perimee', label: 'Périmé', message: 'Calculé à la date de référence du ' + frDate(calc.pit) + ' ; aujourd’hui (Paris) : ' + frDate(today) + '. Recalculez le benchmark.' };
    }
    return { key: 'fixe', label: 'Période fixe', message: 'Période fixe (' + frDate(config.period.start) + ' au ' + frDate(config.period.end) + ') : indépendante de la date du jour.' };
  }
  function defaults(pit, currencyOf) {
    return { contract: CONTRACT, name: 'Benchmark synthétique', components: [], rebalance: 'daily', currency: 'EUR', period: { kind: '1y' }, compare: null, fx: {}, calc: null };
  }
  function equalWeights(n) {
    if (!n) return [];
    var q = Math.floor(10000 / n), out = [];
    for (var i = 0; i < n; i++) out.push((q + (i === n - 1 ? 10000 - q * n : 0)) / 100);
    return out;
  }

  DM.benchmark = Object.assign(DM.benchmark || {}, {
    CONTRACT: CONTRACT, REBALANCE: REBALANCE, REBALANCE_LABELS: REBALANCE_LABELS, CURRENCIES: CURRENCIES, NATURES: NATURES, NATURE_LABELS: NATURE_LABELS,
    PERIODS: PERIODS, PERIOD_LABELS: PERIOD_LABELS, NATURE_RESULT_LABELS: NATURE_RESULT_LABELS, CLOSURE_MAX_BD: CLOSURE_MAX_BD, GAP_TOLERANCE_BD: GAP_TOLERANCE_BD,
    MAX_COMPONENTS: MAX_COMPONENTS, validate: validate, compute: compute, resolvePeriod: resolvePeriod, presetRange: presetRange, isRelative: isRelative,
    requiredSeries: requiredSeries, pairKey: pairKey, totalWeight: totalWeight, nature: nature, toPoints: toPoints, calcRecord: calcRecord,
    validateStored: validateStored, statusOf: statusOf, defaults: defaults, equalWeights: equalWeights, frDate: frDate, daysBetween: daysBetween, parseDay: parse
  });
})(typeof window !== 'undefined' ? (window.DeckMaker = window.DeckMaker || {}) : (globalThis.DeckMaker = globalThis.DeckMaker || {}));
