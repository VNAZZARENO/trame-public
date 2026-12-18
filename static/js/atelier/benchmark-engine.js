/* =============================================================================
   Trame — PHASE 11 (P11-36) : BENCHMARK SYNTHÉTIQUE — MOTEUR FINANCIER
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
   V158 (contre-audit) :
   - D1 : une série identifiée comme taux / spread / ratio / volume (champ ou libellé du catalogue) est refusée (composants et comparaison) ;
     la compatibilité n'est JAMAIS déduite de PX_LAST : nature « non vérifiée » = confirmation explicite de l'utilisateur (levelConfirmed).
   - D2 : disponibilité et ancienneté contrôlées pour TOUTES les séries (composants, comparaison, change), y compris l'observation utilisée à
     la date de base : plus de CINQ jours ouvrés consécutifs sans observation = avertissement, état partiel (jamais « à jour »).
   - D3 : la période est résolue AVANT le contrôle des niveaux ; seuls les niveaux effectivement utilisés (base as-of à fin demandée) sont
     contrôlés ; une observation postérieure à la fin n'a aucun effet (ni sur la performance ni sur le statut).
   - D4 : empreinte déterministe des observations utilisées par série (date + niveau, de la base as-of à la dernière ≤ fin), enregistrée
     dans la trace du calcul et comparée par le Contrôle des automatisations (révision, ajout, suppression).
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

  function confirmMessage(name) {
    return 'La nature de « ' + name + ' » n’est pas vérifiée : déclarez-la (prix ou rendement total) ou confirmez que c’est une série de niveaux (prix ou indice), pas un taux ni un ratio.';
  }
  /* D1 : compatibilité financière. Jamais déduite du champ PX_LAST ; seules les séries IDENTIFIÉES comme taux / spread / ratio / volume
     sont exclues (champ DataLoader, puis libellé, description et univers du catalogue quand ils sont connus). Aucune métadonnée inventée :
     une série qui n'est pas identifiée comme incompatible reste « non vérifiée » tant que l'utilisateur ne déclare pas sa nature. */
  var NON_LEVEL_TOKENS = { YLD: 1, YIELD: 1, YIELDS: 1, SPREAD: 1, SPRD: 1, OAS: 1, ASW: 1, CDS: 1, RATIO: 1, RATIOS: 1, PE: 1, PB: 1, ROE: 1, ROA: 1, VOL: 1, VOLUME: 1,
    VOLATILITY: 1, IMPVOL: 1, DUR: 1, DURATION: 1, CONVEXITY: 1, CHG: 1, PCT: 1, RATE: 1, RATES: 1, DVD: 1, BPS: 1 };
  /* V160 : le mot « yield » seul n'est PAS une preuve (indices « High Yield » = classe d'actifs, niveaux de prix ou de rendement total). Marqueurs FORTS de
     taux (toujours refusés) : yield to maturity / worst, YTM, taux, spread, ratio… ; marqueurs FAIBLES (« dividend yield », « 10Y … yield ») : refusés sauf si le
     libellé annonce un indice ou un rendement total. Ambigu = ni refusé ni accepté d'office : déclaration de nature ou confirmation (V158). */
  var LABEL_RE = /(?:\b(?:taux|rates?|yield to (?:maturity|worst|call|put)|ytm|ytw|ytc|yields? (?:curve|spread|pick-?up)|rendements? (?:a l'echeance|actuariel|courant|du dividende)|spreads?|ratios?|volatilit\w*|implied vol\w*|oas|cds|euribor|libor|sofr|estr|p\/e|price[- ]to[- ]\w+|points? de base)\b|€str)/;
  var WEAK_YIELD_RE = /\b(?:(?:dividend|current|running|gross|net|bond|treasury|government|sovereign|swap|spot|forward|real|nominal|earnings|coupon) yields?|\d+ ?-?(?:y|yr|yrs|year|years|ans?) (?:\w+ ){0,2}yields?)\b/;
  var LEVEL_MARKER_RE = /\b(?:index|indices|indice|total return|price return|net return|rendement total)\b/;
  function foldText(s) { return String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }
  /** Motif d'exclusion (texte) ou null. info : fiche du catalogue { label, description, ticker, universeLabels } (facultative). */
  function incompatibleReason(seriesId, info) {
    var field = String(seriesId).split('|')[2] || '', tokens = field.toUpperCase().split(/[^A-Z0-9]+/).filter(Boolean);
    for (var i = 0; i < tokens.length; i++) {
      if (NON_LEVEL_TOKENS[tokens[i]]) return 'le champ « ' + field + ' » désigne un taux, un spread, un ratio ou une autre donnée qui n’est pas un niveau de prix ou d’indice : un rendement simple n’y a aucun sens.';
    }
    if (info && typeof info === 'object') {
      var labels = Array.isArray(info.universeLabels) ? info.universeLabels : [];
      var text = foldText([info.label, info.description, info.ticker].concat(labels).join(' ')).replace(/taux de change|taux d'echange|exchange rates?|fx rates?/g, ' ');
      var m = LABEL_RE.exec(text) || (LEVEL_MARKER_RE.test(text) ? null : WEAK_YIELD_RE.exec(text));
      if (m) return 'le libellé de la série (« ' + m[0] + ' ») l’identifie comme un taux, un spread ou un ratio, pas comme un niveau de prix ou d’indice : un rendement simple n’y a aucun sens.';
    }
    return null;
  }

  /* --- Jours ouvrés, empreinte ------------------------------------------------------------------------------ */
  function dayNum(day) { return Math.floor(parse(day).getTime() / 86400000); }   // midi UTC : floor (round décalerait d'un jour)
  function isWeekdayNum(n) { var w = (n + 4) % 7; return w !== 0 && w !== 6; }   // 01/01/1970 = jeudi
  /** Nombre de jours ouvrés (lundi à vendredi, sans calendrier de fériés) dans ]a, b]. */
  function weekdaysIn(a, b) { var c = 0, n1 = dayNum(b); for (var n = dayNum(a) + 1; n <= n1; n++) if (isWeekdayNum(n)) c++; return c; }
  function hash53(str) {   // cyrb53 : déterministe, 53 bits
    var h1 = 0xdeadbeef, h2 = 0x41c6ce57;
    for (var i = 0; i < str.length; i++) { var ch = str.charCodeAt(i); h1 = Math.imul(h1 ^ ch, 2654435761); h2 = Math.imul(h2 ^ ch, 1597334677); }
    h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507); h1 ^= Math.imul(h2 ^ (h2 >>> 13), 3266489909);
    h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507); h2 ^= Math.imul(h1 ^ (h1 >>> 13), 3266489909);
    return ('00000000000000' + (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(16)).slice(-14);
  }
  /** Empreinte des observations (date + niveau) comprises entre from et to inclus : { n, fp }. Même fonction au calcul et au Contrôle. */
  function fingerprint(points, from, to) {
    var arr = normalizeSeries(points), s = '', n = 0;
    for (var i = 0; i < arr.length; i++) if (arr[i].date >= from && arr[i].date <= to) { s += arr[i].date + ':' + arr[i].value + ';'; n++; }
    return { n: n, fp: hash53(s) };
  }
  /** Une trace de calcul porte-t-elle l'empreinte de CHAQUE série ? (absente des benchmarks V156 : intégrité historique non certifiée) */
  function hasFingerprints(calc) {
    if (!calc || !Array.isArray(calc.components) || !calc.components.length) return false;
    return calc.components.concat(Array.isArray(calc.others) ? calc.others : []).every(function (r) { return r && typeof r.fp === 'string' && r.fp && Number.isInteger(r.n) && parse(r.from) && parse(r.to); });
  }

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
      if (c.levelConfirmed !== undefined && typeof c.levelConfirmed !== 'boolean') return { error: 'Confirmation de compatibilité invalide.' };
      if (!o.stored && c.nature === 'unknown' && c.levelConfirmed !== true) return { error: confirmMessage(o.label ? o.label(c.seriesId) : c.seriesId), unconfirmed: c.seriesId };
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
      if (k.levelConfirmed !== undefined && typeof k.levelConfirmed !== 'boolean') return { error: 'Confirmation de compatibilité invalide.' };
      if (!o.stored && k.nature === 'unknown' && k.levelConfirmed !== true) return { error: confirmMessage(o.label ? o.label(k.seriesId) : k.seriesId), unconfirmed: k.seriesId };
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
   * @param opts   { pit: 'AAAA-MM-JJ' (Paris), fresh?: (seriesId) → jours d'ancienneté tolérés, label?: (seriesId) → libellé,
   *                 info?: (seriesId) → fiche du catalogue { label, description, ticker, universeLabels } pour l'exclusion D1 }
   * @returns { error, code, ... } | { ok, state, dates, series, compare, perf, compPerf, start, end, ... }
   */
  function compute(config, data, opts) {
    var o = opts || {}, label = function (id) { return o.label ? o.label(id) : id; }, fresh = function (id) { var n = o.fresh ? o.fresh(id) : null; return Number.isFinite(n) && n > 0 ? n : DEFAULT_FRESH_DAYS; };
    var v = validate(config, { label: label });
    if (v.error) return { error: v.error, code: 'config', fxMissing: v.fxMissing, seriesId: v.unconfirmed };
    var ref = config.currency, comps = config.components, fx = config.fx || {};
    var judged = comps.concat(config.compare ? [config.compare] : []);
    for (var u = 0; u < judged.length; u++) {   // D1 : séries identifiées comme taux, spread, ratio… (composants ET comparaison)
      var why = incompatibleReason(judged[u].seriesId, o.info ? o.info(judged[u].seriesId) : null);
      if (why) return { error: '« ' + label(judged[u].seriesId) + ' » ne peut pas entrer dans un benchmark : ' + why, code: 'incompatible', seriesId: judged[u].seriesId };
    }
    var per = resolvePeriod(config.period, o.pit);   // D3 : la période est résolue AVANT tout contrôle de niveau
    if (per.error) return { error: per.error, code: 'period' };
    var ids = requiredSeries(config), S = {};
    for (var i = 0; i < ids.length; i++) {
      var arr = normalizeSeries(((data || {}).levels || {})[ids[i]]);
      if (!arr.length) return { error: 'Aucune observation reçue pour « ' + label(ids[i]) + ' ».', code: 'data-missing', seriesId: ids[i] };
      S[ids[i]] = arr;   // la positivité n'est contrôlée que sur les niveaux EFFECTIVEMENT utilisés (voir leg) : une observation postérieure à la fin est sans effet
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
    var bad = null;   // D3 : premier niveau nul ou négatif effectivement utilisé (base as-of à fin demandée)
    function leg(s) {
      var arrL = S[s.seriesId], f = s.currency === ref ? null : fx[pairKey(s.currency, ref)], arrF = f ? S[f.seriesId] : null, out = [], il = -1, jf = -1;
      for (var t = 0; t < dates.length; t++) {
        while (il + 1 < arrL.length && arrL[il + 1].date <= dates[t]) il++;
        var rate = 1, lv = arrL[il];
        if (lv.value <= 0 && !bad) bad = { id: s.seriesId, date: lv.date };
        if (arrF) {
          while (jf + 1 < arrF.length && arrF[jf + 1].date <= dates[t]) jf++;
          var fv = arrF[jf];
          if (fv.value <= 0) { if (!bad) bad = { id: f.seriesId, date: fv.date }; } else rate = f.quote === 'local_per_ref' ? 1 / fv.value : fv.value;
        }
        out.push(lv.value * rate);
      }
      return out;
    }
    var conv = comps.map(leg), legCompare = config.compare ? leg(config.compare) : null, warnings = [], notes = [];
    if (bad) return { error: '« ' + label(bad.id) + ' » contient un niveau nul ou négatif au ' + frDate(bad.date) + ', utilisé dans le calcul : rendement indéfini.', code: 'bad-level', seriesId: bad.id, date: bad.date };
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
    if (legCompare) compare = legCompare.map(function (x) { return (x / legCompare[0] - 1) * 100; });
    // diagnostics par composant : fermetures probables / observations manquantes (séquences de dates sans observation)
    var obsOn = {};
    comps.forEach(function (c) { var set = {}; S[c.seriesId].forEach(function (p) { set[p.date] = true; }); obsOn[c.seriesId] = set; });
    var endDay = dates[dates.length - 1], warned = {}, win = {}, wgap = {};
    ids.forEach(function (id) {   // D2 + D4 : TOUTES les séries (composants, comparaison, change) ; observation utilisée à la base incluse
      var arrW = S[id], i0 = asofIndex(arrW, dates[0]), i1 = asofIndex(arrW, per.end), worst = { n: 0 }, baseAge = weekdaysIn(arrW[i0].date, dates[0]);
      for (var w = i0 + 1; w <= i1; w++) {
        var miss = weekdaysIn(arrW[w - 1].date, arrW[w].date) - (isWeekdayNum(dayNum(arrW[w].date)) ? 1 : 0);
        if (miss > worst.n) worst = { n: miss, from: arrW[w - 1].date, to: arrW[w].date };
      }
      wgap[id] = baseAge > GAP_TOLERANCE_BD ? { n: baseAge, from: arrW[i0].date, to: dates[0], base: true } : worst;   // l'ancienneté de l'observation de base prime : c'est la même interruption
      var fpr = fingerprint(arrW.slice(i0, i1 + 1), arrW[i0].date, arrW[i1].date);
      win[id] = { from: arrW[i0].date, to: arrW[i1].date, n: fpr.n, fp: fpr.fp };
    });
    var details = comps.map(function (c) {
      var run = 0, closures = 0, missing = 0, maxGap = 0;
      function close(trailing) { if (run) { if (run <= CLOSURE_MAX_BD) closures += run; else { missing += run; } if (run > maxGap && !trailing) maxGap = run; run = 0; } }   // séquence finale : seule la fraîcheur la juge
      for (var t = 1; t < dates.length; t++) { if (obsOn[c.seriesId][dates[t]]) close(false); else run++; }
      close(true);
      var arrC = S[c.seriesId], last = arrC[asofIndex(arrC, per.end)];
      if (maxGap > GAP_TOLERANCE_BD) { warned[c.seriesId] = true; warnings.push('« ' + label(c.seriesId) + ' » : ' + maxGap + ' dates consécutives sans observation (seuil ' + GAP_TOLERANCE_BD + ') : observations manquantes, dernier niveau reporté.'); }
      return { seriesId: c.seriesId, currency: c.currency, firstObs: arrC[0].date, lastObs: last.date, lastValue: last.value, closures: closures, missing: missing, maxGapBd: maxGap,
        from: win[c.seriesId].from, to: win[c.seriesId].to, n: win[c.seriesId].n, fp: win[c.seriesId].fp };
    });
    var others = [];
    ids.forEach(function (id) {
      var arrX = S[id], last = arrX[asofIndex(arrX, per.end)], gap = daysBetween(last.date, per.end), role = comps.some(function (c) { return c.seriesId === id; }) ? 'component' : (config.compare && config.compare.seriesId === id ? 'compare' : 'fx');
      if (role !== 'component') others.push({ seriesId: id, role: role, lastObs: last.date, lastValue: last.value, from: win[id].from, to: win[id].to, n: win[id].n, fp: win[id].fp });
      var wg = wgap[id], roleName = { component: 'composant', compare: 'comparaison', fx: 'change' }[role];
      if (wg.n > GAP_TOLERANCE_BD && !warned[id]) {
        warned[id] = true;
        warnings.push(wg.base
          ? '« ' + label(id) + ' » (' + roleName + ') : l’observation utilisée à la date de base (' + frDate(wg.to) + ') date du ' + frDate(wg.from) + ', soit ' + wg.n + ' jours ouvrés sans observation (seuil ' + GAP_TOLERANCE_BD + ') : benchmark non certifié à jour.'
          : '« ' + label(id) + ' » (' + roleName + ') : ' + wg.n + ' jours ouvrés consécutifs sans observation entre le ' + frDate(wg.from) + ' et le ' + frDate(wg.to) + ' (seuil ' + GAP_TOLERANCE_BD + ') : dernier niveau reporté, sans certitude de fermeture de marché ; benchmark non certifié à jour.');
      }
      if (gap > fresh(id)) warnings.push('« ' + label(id) + ' » : dernière observation le ' + frDate(last.date) + ', ' + gap + ' jour(s) avant la fin demandée (' + frDate(per.end) + ') ; seuil de fraîcheur ' + fresh(id) + ' jours : benchmark non certifié à jour.');
    });
    judged.forEach(function (s) {
      if (s.nature === 'unknown') notes.push('« ' + label(s.seriesId) + ' » : nature non précisée ; compatibilité (série de niveaux) confirmée par l’utilisateur, non vérifiée automatiquement.');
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
      warnings: res.warnings.slice(0, 6),
      components: res.components.map(function (c) { return { seriesId: c.seriesId, lastObs: c.lastObs, lastValue: c.lastValue, from: c.from, to: c.to, n: c.n, fp: c.fp }; }),
      others: res.others.map(function (c) { return { seriesId: c.seriesId, role: c.role, lastObs: c.lastObs, lastValue: c.lastValue, from: c.from, to: c.to, n: c.n, fp: c.fp }; }) };
  }
  var TOP_KEYS = ['contract', 'name', 'components', 'rebalance', 'currency', 'period', 'compare', 'fx', 'calc'];
  function onlyKeys(o, keys) { return Object.keys(o).every(function (k) { return keys.indexOf(k) !== -1; }); }
  /** Contrôle STRICT d'une configuration ENREGISTRÉE (clés connues, trace du calcul) ; miroir Python : trame/benchmark.py. */
  function validateStored(config) {
    var v = validate(config, { stored: true });   // une configuration V156 « non vérifiée » sans confirmation reste lisible (le recalcul la refusera)
    if (v.error) return v;
    if (!onlyKeys(config, TOP_KEYS)) return { error: 'Clé inconnue dans le benchmark.' };
    if (!config.components.every(function (c) { return onlyKeys(c, ['seriesId', 'weight', 'currency', 'nature', 'levelConfirmed']); })) return { error: 'Clé inconnue dans un composant.' };
    if (config.compare && !onlyKeys(config.compare, ['seriesId', 'currency', 'nature', 'levelConfirmed'])) return { error: 'Clé inconnue dans la comparaison.' };
    if (!onlyKeys(config.period, ['kind', 'start', 'end'])) return { error: 'Clé inconnue dans la période.' };
    var c = config.calc;
    if (c === null || c === undefined) return { ok: true };
    if (!isPlain(c) || ['ok', 'partial'].indexOf(c.state) === -1 || !parse(c.pit) || !parse(c.start) || !parse(c.end) || !parse(c.requestedStart) || !parse(c.requestedEnd) ||
        !Number.isInteger(c.observations) || c.observations < 2 || typeof c.perf !== 'number' || !isFinite(c.perf) || !Array.isArray(c.components) || !Array.isArray(c.warnings)) return { error: 'Trace du dernier calcul invalide.' };
    var recs = c.components.concat(Array.isArray(c.others) ? c.others : []);
    if (recs.some(function (r) { return !isPlain(r) || (r.fp !== undefined && (typeof r.fp !== 'string' || !r.fp || !Number.isInteger(r.n) || r.n < 1 || !parse(r.from) || !parse(r.to) || r.from > r.to)); })) return { error: 'Empreinte historique invalide dans la trace du calcul.' };
    return { ok: true };
  }
  /** État d'automatisation d'un benchmark (miroir Python : trame/benchmark.py:etat). Jamais « à jour » si le calcul est partiel ; une période fixe
      ne masque jamais une erreur ou un calcul partiel. runtime : état de session { kind: 'error', message }. */
  function statusOf(config, today, runtime) {
    if (runtime && runtime.kind === 'error') return { key: 'erreur', label: 'Échec d’actualisation', message: runtime.message };
    var calc = config && config.calc;
    if (!calc) return { key: 'jamais', label: 'Jamais calculé', message: 'Aucun calcul enregistré.' };
    if (calc.state !== 'ok') return { key: 'partielle', label: 'Partiel : non certifié à jour', message: (calc.warnings || [])[0] || 'Séries incomplètes ou anciennes.' };
    if (!hasFingerprints(calc)) return { key: 'perimee', label: 'Intégrité historique non certifiée', message: 'Calcul ancien : recalculez le benchmark pour vérifier les historiques.' };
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
    validateStored: validateStored, statusOf: statusOf, incompatibleReason: incompatibleReason, fingerprint: fingerprint, hasFingerprints: hasFingerprints,
    normalizeSeries: normalizeSeries, weekdaysIn: weekdaysIn, defaults: defaults, equalWeights: equalWeights, frDate: frDate, daysBetween: daysBetween, parseDay: parse
  });
})(typeof window !== 'undefined' ? (window.DeckMaker = window.DeckMaker || {}) : (globalThis.DeckMaker = globalThis.DeckMaker || {}));
