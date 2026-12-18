/* =============================================================================
   Trame — PHASE 5 (TASK 17, 21, 22) : moteur des automatisations de cellules
   -----------------------------------------------------------------------------
   Publie DM.tableData : calcul PUR (aucun accès réseau, aucun accès au DOM, aucune
   écriture dans le projet) de la date demandée par une règle (binding.dateRule), de
   l'observation réellement trouvée dans les points du DataLoader, et de la répartition
   d'une règle sur une plage de cellules.

   Conventions validées (28/10/2026) :
   - jours = jours CALENDAIRES, week-ends inclus (5 jours avant le 31/08 = 26/08) ;
   - YTD = date de référence au 31/12 de l'année N−1, sans calcul de performance ;
   - règle fin de mois : référence au dernier jour du mois → les décalages en mois et
     années tombent sur le dernier jour du mois cible ; sinon même jour, borné au mois ;
   - fallback : dernière observation ≤ date demandée, ancienneté bornée selon la fréquence
     (seuils NON validés comme conventions métier : configurables) ; « Dernière disponible »
     n'est pas bornée mais signale une observation ancienne ;
   - jamais d'observation postérieure à la date demandée, jamais de valeur inventée ;
   - référence = dateRule.reference si présente, sinon project.reportingDate, jamais la date du PC.
   ========================================================================== */
(function (DM) {
  'use strict';

  /* Seuils d'ancienneté (jours calendaires) par fréquence d'observation du catalogue. Mesuré le 28/10 sur le
     DataLoader réel : séries quotidiennes aux jours ouvrés (écart max 3-4 j), mensuelles en fin de mois (31 j).
     Surcharge : window.TRAME_TOLERANCES_OBSERVATION = { daily: 10, … } (entiers > 0). */
  var TOLERANCE_DAYS = { daily: 7, weekly: 14, monthly: 45, quarterly: 120, semiannual: 200, annual: 400, irregular: 7, unknown: 7 };
  (function override() {
    var o = typeof window !== 'undefined' && window.TRAME_TOLERANCES_OBSERVATION;
    if (!o || typeof o !== 'object') return;
    Object.keys(TOLERANCE_DAYS).forEach(function (k) {
      if (Number.isInteger(o[k]) && o[k] > 0) TOLERANCE_DAYS[k] = o[k];
    });
  })();
  var MAX_N = 10000;
  var POINTS_LIMIT = 5000;   // /api/donnees/points?n=… : au-delà l'historique ancien n'est pas chargé
  var UNIT_LABELS = { days: ['jour', 'jours'], months: ['mois', 'mois'], years: ['an', 'ans'] };
  var KINDS = ['report', 'latest', 'ytd', 'fixed', 'offset', 'calendar'];
  var CAL_DIRS = ['past', 'present', 'future'];
  var CAL_UNITS = ['days', 'weeks', 'months', 'years'];
  var ISO = /^(19|20|21)\d{2}-\d{2}-\d{2}$/;
  var DAY_MS = 86400000;

  /* --- Dates (UTC midi : aucun décalage d'heure d'été) ------------------------- */
  function parseDay(v) {
    if (typeof v !== 'string' || !ISO.test(v)) return null;
    var d = new Date(v + 'T12:00:00Z');
    return Number.isFinite(d.getTime()) && d.toISOString().slice(0, 10) === v ? d : null;
  }
  function iso(d) { return d.toISOString().slice(0, 10); }
  function day(y, m, dd) { return new Date(Date.UTC(y, m, dd, 12)); }
  function lastDay(y, m) { return new Date(Date.UTC(y, m + 1, 0, 12)).getUTCDate(); }
  function isMonthEnd(d) { return d.getUTCDate() === lastDay(d.getUTCFullYear(), d.getUTCMonth()); }
  function addDays(d, n) { return new Date(d.getTime() + n * DAY_MS); }
  /** n mois (négatif = en arrière) ; règle fin de mois. */
  function shiftMonths(d, n) {
    var y = d.getUTCFullYear(), m = d.getUTCMonth() + n;
    var ty = y + Math.floor(m / 12), tm = ((m % 12) + 12) % 12, last = lastDay(ty, tm);
    return day(ty, tm, isMonthEnd(d) ? last : Math.min(d.getUTCDate(), last));
  }
  function frDate(v) { return typeof v === 'string' && v.length >= 10 ? v.slice(8, 10) + '/' + v.slice(5, 7) + '/' + v.slice(0, 4) : '—'; }
  function daysBetween(a, b) { return Math.round((parseDay(b).getTime() - parseDay(a).getTime()) / DAY_MS); }

  /* --- Règles ----------------------------------------------------------------- */

  /** Message d'erreur de saisie, ou null. Un champ vide n'est JAMAIS zéro (anomalie du POC : Number('') = 0). */
  function ruleError(rule) {
    if (!rule || typeof rule !== 'object') return 'Règle de date absente.';
    if (KINDS.indexOf(rule.kind) === -1) return 'Règle de date inconnue.';
    if (rule.reference !== undefined && !parseDay(rule.reference)) return 'Date de départ invalide.';
    if (rule.kind === 'fixed') return parseDay(rule.date) ? null : 'Date précise invalide ou vide.';
    if (rule.kind === 'calendar') return calendarError(rule);
    if (rule.kind !== 'offset') return null;
    if (rule.n === '' || rule.n === null || rule.n === undefined) return 'Nombre manquant.';
    if (typeof rule.n !== 'number' || !Number.isInteger(rule.n)) return 'Nombre entier attendu.';
    if (rule.n < 0) return 'Nombre négatif refusé.';
    if (rule.n > MAX_N) return 'Nombre trop grand (' + MAX_N + ' au plus).';
    if (!UNIT_LABELS[rule.unit]) return 'Unité inconnue.';
    return null;
  }
  /** Date interne Trame : passé, aujourd'hui ou futur. Jamais une règle financière. n de 1 à MAX_N ; semaines = 7 jours calendaires. */
  function calendarError(rule) {
    if (CAL_DIRS.indexOf(rule.direction) === -1) return 'Direction inconnue.';
    if (rule.direction === 'present') return null;
    if (rule.n === '' || rule.n === null || rule.n === undefined) return 'Nombre manquant.';
    if (typeof rule.n !== 'number' || !Number.isInteger(rule.n)) return 'Nombre entier attendu.';
    if (rule.n < 1) return 'Décalage : 1 au moins.';
    if (rule.n > MAX_N) return 'Nombre trop grand (' + MAX_N + ' au plus).';
    if (CAL_UNITS.indexOf(rule.unit) === -1) return 'Unité inconnue.';
    return null;
  }

  /** Lit le champ « nombre » de l'interface : entier ≥ 0, sinon la saisie brute (refusée par ruleError). */
  function parseCount(text) {
    var t = String(text === undefined || text === null ? '' : text).trim();
    if (t === '') return '';
    return /^\d{1,6}$/.test(t) ? Number(t) : t;
  }

  /** Règle propre au contrat (clés exactes) : aucune clé d'interface ne part dans le modèle. */
  function cleanRule(rule) {
    var out = { kind: rule.kind };
    if (rule.kind === 'fixed') out.date = rule.date;
    if (rule.kind === 'offset') { out.n = rule.n; out.unit = rule.unit; }
    if (rule.kind === 'calendar') {
      out.direction = rule.direction;
      if (rule.direction !== 'present') { out.n = rule.n; out.unit = rule.unit; }
    }
    // P10-26 (D2) : plus d'ancre `reference` écrite pour une règle de cellule ou de texte (ancre = Paris)
    return out;
  }

  /* P10-26 (arbitrage, 19/11/2026) : ancre PIT AUTOMATIQUE = date du jour à Paris (Europe/Paris) pour toute règle variable, anciennes comme nouvelles.
     Le paramètre reportingDate des appelants est conservé pour compatibilité de signature mais n'ancre plus aucune règle. `rule.reference` (date de fin fixe
     d'une série de graphique, P9-07) reste honorée tant que P10-25 n'a pas refondu les graphiques ; les règles de CELLULE n'en écrivent plus. */
  /* P11-08 : UNE source d'horloge. parisNow() = date civile COURANTE à Paris (horloge injectable window.TRAME_PARIS_TODAY pour les
     tests, sinon Intl Europe/Paris : ni UTC, ni fuseau du navigateur, ni dernière observation). parisToday() = ancre EN VIGUEUR :
     celle de l'opération en cours (withAnchor) si elle existe, sinon la date courante. Une opération qui traverse minuit utilise donc
     la MÊME ancre du début à la fin (résolution de toutes ses automatisations et validation de la transaction). */
  function civilParis() {
    var o = typeof window !== 'undefined' ? window.TRAME_PARIS_TODAY : null, v = typeof o === 'function' ? o() : o;
    if (typeof v === 'string' && parseDay(v)) return v;   // horloge contrôlée (tests) : jamais l'horloge de la machine modifiée
    var parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Paris', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
    return parts;
  }
  /* Date d'arrêté de la présentation ouverte (project.pitAnchor, 08/12/2026) : 'previous-business-day' = clôture du jour ouvré
     précédent (lundi → vendredi), pour les présentations préparées le matin avant la clôture du jour (Réunion de gestion). Les
     périodes (5 jours, 1 mois, YTD…) partent alors de cette clôture, comme dans l'Excel de la réunion. Sans réglage : date du jour.
     Le moteur agent reçoit du serveur une ancre déjà arrêtée (window.TRAME_PARIS_EXACT) : jamais décalée deux fois. */
  /* 15/12/2026 : project.pitAnchor accepte aussi une DATE FIXE (AAAA-MM-JJ) choisie dans le Workspace (« Date d'arrêté ») : toutes
     les règles relatives partent de cette date, jamais postérieure à aujourd'hui (Paris). Jours ouvrés = calendrier Euronext Paris
     (week-ends, 1er janvier, Vendredi saint, lundi de Pâques, 1er mai, 25 et 26 décembre), miroir de agent_api.py. */
  var PIT_ANCHORS = ['previous-business-day'], closing = null;
  function isFixedPit(v) { return typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v) && !!parseDay(v); }
  function easter(y) {
    var a = y % 19, b = Math.floor(y / 100), c = y % 100, d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3),
      h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451),
      month = Math.floor((h + l - 7 * m + 114) / 31), day = ((h + l - 7 * m + 114) % 31) + 1;
    return new Date(Date.UTC(y, month - 1, day));
  }
  function isMarketDay(v) {
    var d = typeof v === 'string' ? parseDay(v) : v;
    if (!d || d.getUTCDay() === 0 || d.getUTCDay() === 6) return false;
    var y = d.getUTCFullYear(), md = iso(d).slice(5), e = easter(y);
    if (['01-01', '05-01', '12-25', '12-26'].indexOf(md) !== -1) return false;
    var day = iso(d);
    return day !== iso(addDays(e, -2)) && day !== iso(addDays(e, 1));
  }
  function previousBusinessDay(v) {
    var d = parseDay(v);
    if (!d) return v;
    do { d = addDays(d, -1); } while (!isMarketDay(d));
    return iso(d);
  }
  /** Dernier jour de bourse de la semaine (lundi → vendredi) qui précède celle de v : le vendredi, ou la veille ouvrée s'il est férié. */
  function previousWeekClose(v) {
    var d = parseDay(v);
    if (!d) return null;
    var sunday = addDays(d, -((d.getUTCDay() + 6) % 7) - 1);
    while (!isMarketDay(sunday)) sunday = addDays(sunday, -1);
    return iso(sunday);
  }
  function parisNow() {
    var v = civilParis(), exact = typeof window !== 'undefined' && window.TRAME_PARIS_EXACT === true;
    if (exact) return v;
    if (isFixedPit(closing)) return closing < v ? closing : v;
    return closing === 'previous-business-day' ? previousBusinessDay(v) : v;
  }
  function setPitAnchor(mode) { closing = PIT_ANCHORS.indexOf(mode) !== -1 || isFixedPit(mode) ? mode : null; }
  function pitAnchor() { return closing; }
  /** Libellé de l'ancre en vigueur pour l'interface (« Aujourd’hui à Paris », « Clôture de la veille » ou « Date d’arrêté »). */
  function anchorLabel() { return isFixedPit(closing) ? 'Date d’arrêté' : closing === 'previous-business-day' ? 'Clôture de la veille' : 'Aujourd’hui à Paris'; }
  var scopedAnchor = null;
  function parisToday() { return scopedAnchor || parisNow(); }
  /** Exécute fn (SYNCHRONE) avec `day` comme ancre en vigueur ; l'ancre précédente est toujours restaurée (aucune fuite possible). */
  function withAnchor(day, fn) {
    var previous = scopedAnchor;
    if (parseDay(day)) scopedAnchor = day;
    try { return fn(); } finally { scopedAnchor = previous; }
  }
  /* P11-08 (arbitrage D) : project.reportingDate n'est PLUS un point d'ancrage manuel mais la métadonnée « date de référence de la dernière
     actualisation COMPLÈTE réussie ». Une présentation antérieure à P11-08 (sans project.pitContract) porte l'ancienne date MANUELLE : elle
     n'est jamais prise pour la preuve d'une actualisation (null) ; elle n'est pas modifiée à l'ouverture, remplacée à la première
     actualisation complète. */
  var PIT_CONTRACT = 'trame-pit-1';
  function lastCompleteRefresh(project) {
    return project && project.pitContract === PIT_CONTRACT && parseDay(project.reportingDate) ? project.reportingDate : null;
  }
  /* Drapeau de TEST uniquement (window.TRAME_LEGACY_REPORTING_CLOCK, jamais posé par l'application) : rejoue les anciennes suites de calcul pur, écrites avec une date
     de reporting passée en paramètre, comme si cette date était « aujourd'hui ». Sans drapeau, reportingDate n'a aucun effet (voir test_p10_26_modele_dates). */
  function anchorToday(reportingDate) {
    return typeof window !== 'undefined' && window.TRAME_LEGACY_REPORTING_CLOCK === true && parseDay(reportingDate) ? reportingDate : parisToday();
  }
  /* D2 : toute règle variable s'ancre sur Paris ; une ancienne `dateRule.reference` ne fige plus la date de calcul. */
  function referenceOf(rule, reportingDate) {
    return anchorToday(reportingDate);
  }

  /** { date, reference } ou { error } : date demandée par la règle. */
  function requestedDate(rule, reportingDate) {
    var e = ruleError(rule);
    if (e) return { error: e };
    if (rule.kind === 'fixed') {
      var rep = parseDay(anchorToday(reportingDate));
      if (rule.date > iso(rep)) return { error: 'Date précise postérieure à aujourd’hui (' + frDate(iso(rep)) + ').' };
      return { date: rule.date, reference: iso(rep) };
    }
    if (rule.kind === 'calendar') return requestedFrom(rule, referenceOf(rule, reportingDate));
    return requestedFrom(rule, referenceOf(rule, reportingDate));
  }
  /** Date demandée par une règle VARIABLE relativement à une date de départ EXPLICITE (usage interne : début d'une période de graphique calculé depuis sa fin fixe,
      début d'un ancien horizon level-return-1 calculé depuis sa fin fixe). Jamais utilisée pour ancrer une règle sur une ancienne `reference`. */
  function requestedFrom(rule, refText) {
    var e = ruleError(rule);
    if (e) return { error: e };
    var ref = parseDay(refText);
    if (!ref) return { error: 'Date de référence invalide.' };
    var d;
    if (rule.kind === 'calendar') {
      var sign = rule.direction === 'past' ? -1 : rule.direction === 'future' ? 1 : 0;
      if (!sign) d = ref;
      else if (rule.unit === 'days' || rule.unit === 'weeks') d = addDays(ref, sign * rule.n * (rule.unit === 'weeks' ? 7 : 1));
      else d = shiftMonths(ref, sign * (rule.unit === 'years' ? 12 * rule.n : rule.n));
    } else if (rule.kind === 'report' || rule.kind === 'latest') d = ref;
    else if (rule.kind === 'ytd') d = day(ref.getUTCFullYear() - 1, 11, 31);
    else if (rule.unit === 'days') d = addDays(ref, -rule.n);
    else d = shiftMonths(ref, -(rule.unit === 'years' ? 12 * rule.n : rule.n));
    if (!d || !Number.isFinite(d.getTime()) || d.getUTCFullYear() < 1900 || d.getUTCFullYear() > 2199) return { error: 'Date demandée hors limites (1900-2199).' };
    if (!parseDay(iso(d))) return { error: 'Date demandée invalide.' };
    return { date: iso(d), reference: iso(ref) };
  }

  /* --- Observations -------------------------------------------------------------- */

  /** Points du DataLoader → [{date:'AAAA-MM-JJ', value}] triés, sans doublon de date (la dernière lue l'emporte). */
  function normalizePoints(points) {
    var byDate = {};
    (Array.isArray(points) ? points : []).forEach(function (p) {
      var d = p && typeof p.date === 'string' ? p.date.slice(0, 10) : null;
      if (d && parseDay(d)) byDate[d] = p.value;
    });
    return Object.keys(byDate).sort().map(function (d) { return { date: d, value: byDate[d] }; });
  }

  function tolerance(frequency) { return TOLERANCE_DAYS[frequency] || TOLERANCE_DAYS.unknown; }

  /** Dernier indice dont la date est ≤ requested (-1 si aucun). */
  function lastAtOrBefore(points, requested) {
    var lo = 0, hi = points.length - 1, found = -1;
    while (lo <= hi) {
      var mid = (lo + hi) >> 1;
      if (points[mid].date <= requested) { found = mid; lo = mid + 1; } else hi = mid - 1;
    }
    return found;
  }

  /**
   * Observation pour une date demandée.
   * @param points  normalisés (normalizePoints)
   * @param opts    { frequency, unbounded (Dernière disponible), truncated (historique chargé incomplet) }
   * @returns {{value, observed, requested, gapDays, warning?}|{error, lastAvailable?}}
   */
  function observe(points, requested, opts) {
    var o = opts || {};
    if (!points.length) return { error: 'Aucune observation pour cette série dans le DataLoader.' };
    var i = lastAtOrBefore(points, requested);
    var last = points[points.length - 1].date;
    if (i < 0) {
      return o.truncated
        ? { error: 'Historique chargé insuffisant : premier point lu le ' + frDate(points[0].date) + '.', lastAvailable: last }
        : { error: 'Aucune observation au ' + frDate(requested) + ' ou avant (première le ' + frDate(points[0].date) + ').', lastAvailable: last };
    }
    var p = points[i];
    if (typeof p.value !== 'number' || !Number.isFinite(p.value)) {
      return { error: 'Valeur absente ou invalide au ' + frDate(p.date) + '.', lastAvailable: last };
    }
    var gap = daysBetween(p.date, requested), max = Number.isInteger(o.maxGap) && o.maxGap >= 0 ? o.maxGap : tolerance(o.frequency);   // P10-26 : seuil explicite (réglage avancé)
    var out = { value: p.value, observed: p.date, requested: requested, gapDays: gap, threshold: max };
    if (gap > max) {
      if (!o.unbounded) {
        var msg = 'Observation trop ancienne : dernière disponible le ' + frDate(p.date) + ' (écart ' + gap + ' j, seuil ' + max + ' j).';
        // P10.5-13 : flexible est réservé à la confirmation humaine du Workspace. Sans ce drapeau, le refus strict est inchangé
        // (actualisation, API agent, performances déjà enregistrées). Aucune date ni valeur n'est inventée.
        if (o.flexible) { out.confirmable = true; out.warning = msg; return out; }
        return { error: msg, lastAvailable: p.date, code: 'stale' };
      }
      out.warning = 'Observation ancienne : ' + gap + ' j avant la date demandée.';
    }
    return out;
  }

  /** Règle + points → résultat complet (date demandée, observation, valeur brute) ou { error }. */
  function resolve(rule, points, ctx) {
    var c = ctx || {};
    if (rule && rule.kind === 'calendar') return { error: 'Règle calendaire réservée à une date interne : aucune observation financière n’est lue.' };
    var req = requestedDate(rule, c.reportingDate);
    if (req.error) return { error: req.error };
    var pts = normalizePoints(points);
    var res = observe(pts, req.date, { frequency: c.frequency, unbounded: rule.kind === 'latest', truncated: Array.isArray(points) && points.length >= POINTS_LIMIT, flexible: !!c.flexible });
    if (res.error) return res;
    res.reference = req.reference;
    return res;
  }

  /* --- Libellés ------------------------------------------------------------------- */
  function unitText(n, unit) {
    if (unit === 'weeks') return n > 1 ? 'semaines' : 'semaine';
    var u = UNIT_LABELS[unit]; return u ? (n > 1 ? u[1] : u[0]) : unit;
  }
  function describe(rule) {
    if (!rule) return 'Règle de date non définie';
    var t = rule.kind === 'report' ? 'Aujourd’hui (Paris)'
      : rule.kind === 'latest' ? 'Dernière disponible'
      : rule.kind === 'ytd' ? 'YTD (31/12 N−1)'
      : rule.kind === 'fixed' ? 'Date précise ' + frDate(rule.date)
      : rule.kind === 'offset' ? rule.n + ' ' + unitText(rule.n, rule.unit) + ' avant'
      : rule.kind === 'calendar' ? (rule.direction === 'present' ? 'Aujourd’hui (Paris)' : rule.direction === 'future'
        ? rule.n + ' ' + unitText(rule.n, rule.unit) + ' après' : rule.n + ' ' + unitText(rule.n, rule.unit) + ' avant')
      : 'Règle inconnue';
    if (rule.kind !== 'fixed' && typeof rule.reference === 'string') t += (rule.kind === 'report' ? ' · ' : ' · depuis le ') + frDate(rule.reference);
    return t;
  }

  /* --- P9-07 : période d'une série de graphique (dateRule de sa liaison « series ») ------------------------
     Début = règle offset (n ≥ 1) / ytd / fixed calculée depuis la FIN ; fin = reference si présente (date fixe), sinon la
     date du reporting (la profondeur suit le reporting). Points = dernière observation de chaque mois dans [début, fin]
     (même réduction mensuelle que /api/donnees/points?periodicite=mensuelle), jamais une observation postérieure. */
  var PERIOD_KINDS = ['offset', 'ytd', 'fixed'];
  function periodError(rule) {
    if (!rule || typeof rule !== 'object') return 'Période non définie.';
    if (PERIOD_KINDS.indexOf(rule.kind) === -1) return 'Période inconnue : durée, YTD ou date de début précise.';
    if (rule.reference !== undefined && !parseDay(rule.reference)) return 'Date de fin invalide.';
    if (rule.kind === 'fixed') return parseDay(rule.date) ? null : 'Date de début invalide ou vide.';
    if (rule.end !== undefined) {   // P10-25 : fin RELATIVE (exclusive de la fin fixe)
      if (rule.kind === 'fixed' || rule.reference !== undefined) return 'Fin relative incompatible avec une date fixe.';
      var ee = rule.end && rule.end.kind === 'offset' ? ruleError(rule.end) : 'Fin relative invalide.';
      if (ee || rule.end.n < 1) return ee || 'Fin relative : 1 au moins.';
    }
    if (rule.kind === 'offset') { var e = ruleError(rule); return e || (rule.n < 1 ? 'Durée : 1 au moins.' : null); }
    return null;
  }
  /** opts.ytdJan1 (P10-25, liaison portant `frequency`) : YTD = depuis le 1er janvier de l'année de fin ; sinon convention historique P9-07 (31/12 N−1).
      Avec une fin RELATIVE (rule.end), les deux bornes reculent depuis aujourd'hui à Paris (POC n°20) ; sans fin relative, le début recule depuis la fin
      (historique : identique quand la fin est aujourd'hui ; fin fixe `reference` : début calculé depuis cette date fixe). */
  function chartPeriod(rule, reportingDate, opts) {
    var e = periodError(rule), o = opts || {};
    if (e) return { error: e };
    var today = anchorToday(reportingDate);
    var end = typeof rule.reference === 'string' ? rule.reference : rule.end ? requestedFrom(rule.end, today).date : today;   // fin FIXE explicite (P9-07) ; fin relative (P10-25) ; sinon Paris (D2)
    if (!parseDay(end)) return { error: end ? 'Date de fin invalide.' : 'Date du reporting non définie : choisissez une autre date de départ.' };
    if (typeof rule.reference === 'string' && rule.reference > anchorToday(reportingDate)) {
      return { error: 'Date de fin postérieure à aujourd’hui (' + frDate(anchorToday(reportingDate)) + ').' };
    }
    var start = rule.kind === 'fixed' ? rule.date : rule.kind === 'ytd' && o.ytdJan1 ? end.slice(0, 4) + '-01-01'
      : requestedFrom(rule.kind === 'ytd' ? { kind: 'ytd' } : { kind: 'offset', n: rule.n, unit: rule.unit }, rule.end ? today : end).date;
    if (!start) return { error: 'Date de début incalculable.' };
    if (start > end) return { error: 'Date de début (' + frDate(start) + ') postérieure à la date de fin (' + frDate(end) + ').' };
    return { start: start, end: end };
  }
  /* P10-25 (arbitrage du 23/11) : fréquence des points = dernière observation RÉELLE de chaque période calendaire (semaine ISO lundi→dimanche,
     mois, trimestre civil, année civile) ; « source » et « daily » : toutes les observations. Jamais d'interpolation, de point inventé ni déplacé ;
     une fréquence plus fine que la source ne crée aucun point. Les observations sources ne sont jamais modifiées. */
  var SAMPLINGS = ['source', 'daily', 'weekly', 'monthly', 'quarterly', 'yearly'];
  function periodKey(date, f) {
    var y = +date.slice(0, 4), m = +date.slice(5, 7) - 1;
    if (f === 'weekly') return Math.floor((Date.UTC(y, m, +date.slice(8, 10)) / DAY_MS + 3) / 7);   // 01/01/1970 = jeudi : semaines du lundi au dimanche
    if (f === 'monthly') return y * 12 + m;
    if (f === 'quarterly') return y * 4 + Math.floor(m / 3);
    if (f === 'yearly') return y;
    return date;
  }
  /** Points triés par date → points retenus pour la fréquence f (références vers les observations d'origine, jamais modifiées). */
  function samplePoints(points, f) {
    if (f === 'source' || f === 'daily' || SAMPLINGS.indexOf(f) === -1) return points.slice();
    var out = [], last = null;
    points.forEach(function (p) { var k = periodKey(p.date, f); if (out.length && last === k) out[out.length - 1] = p; else { out.push(p); last = k; } });
    return out;
  }
  /** Points du DataLoader (bruts) → { points:[{date, value}], start, end, observed, gapDays, raw, warning? } | { error, lastAvailable? }. opts.sampling : fréquence (P10-25). */
  function periodPoints(points, period, opts) {
    var o = opts || {}, all = normalizePoints(points), truncated = Array.isArray(points) && points.length >= POINTS_LIMIT;
    var inside = all.filter(function (p) { return p.date >= period.start && p.date <= period.end && typeof p.value === 'number' && Number.isFinite(p.value); });
    if (!inside.length) return { error: 'Aucune observation du ' + frDate(period.start) + ' au ' + frDate(period.end) + '.', lastAvailable: all.length ? all[all.length - 1].date : null };
    var end = observe(all, period.end, { frequency: o.frequency, truncated: truncated, flexible: !!o.flexible });   // fin : mêmes seuils ; flexible = confirmation Workspace seulement
    if (end.error) return end;
    var kept = samplePoints(inside, o.sampling || 'monthly');   // sans fréquence enregistrée : réduction mensuelle historique (P9-07). Jamais de point inventé.
    var out = { points: kept, start: period.start, end: period.end, observed: end.observed, gapDays: end.gapDays, raw: inside.length };
    if (truncated && all[0].date > period.start) out.warning = 'Historique chargé incomplet : premier point lu le ' + frDate(all[0].date) + '.';
    if (end.confirmable) {
      out.confirmable = true; out.threshold = end.threshold; out.requested = end.requested;
      out.warning = out.warning ? out.warning + ' ' + end.warning : end.warning;
    }
    return out;
  }
  function describePeriod(rule) {
    if (!rule) return 'Période non définie';
    var t = rule.kind === 'ytd' ? 'YTD (31/12 N−1)' : rule.kind === 'fixed' ? 'Depuis le ' + frDate(rule.date)
      : rule.kind === 'offset' ? rule.n + ' ' + unitText(rule.n, rule.unit) : 'Période inconnue';
    return t + (typeof rule.reference === 'string' ? ' · jusqu’au ' + frDate(rule.reference) : ' · jusqu’à aujourd’hui (Paris)');
  }

  /* --- Répartition (TASK 22) -------------------------------------------------------- */

  /**
   * Rang de chaque cellule selon le mode : 'same' (0 partout), 'cols' (rang de la colonne parmi les colonnes
   * sélectionnées : chaque colonne reçoit sa date, toutes ses lignes la même), 'rows' (idem par ligne),
   * 'sequence' (ordre de lecture : ligne par ligne, de gauche à droite).
   * @param cells [{id, row, col}]
   */
  function ranks(cells, mode) {
    var out = {};
    if (mode === 'cols' || mode === 'rows') {
      var key = mode === 'cols' ? 'col' : 'row';
      var distinct = cells.map(function (c) { return c[key]; }).filter(function (v, i, a) { return a.indexOf(v) === i; }).sort(function (a, b) { return a - b; });
      cells.forEach(function (c) { out[c.id] = distinct.indexOf(c[key]); });
      return { ranks: out, count: distinct.length };
    }
    var sorted = cells.slice().sort(function (a, b) { return a.row - b.row || a.col - b.col; });
    sorted.forEach(function (c, i) { out[c.id] = mode === 'sequence' ? i : 0; });
    return { ranks: out, count: mode === 'sequence' ? sorted.length : 1 };
  }

  /**
   * Règle de chaque cellule à partir d'une règle de départ et d'un pas.
   * @param base  règle de la 1re cellule (report, offset ou fixed ; même unité que le pas pour offset)
   * @param opts  { mode: same|cols|rows|sequence, step: entier ≥ 1, unit: days|months|years, order: 'desc' (récent → ancien) | 'asc' }
   * @returns {{rules:Object<id,rule>}|{error}}
   */
  function distribute(cells, base, opts) {
    var o = opts || {}, mode = o.mode || 'same';
    var e = ruleError(base);
    if (e) return { error: e };
    var r = ranks(cells, mode), rules = {};
    if (mode === 'same') { cells.forEach(function (c) { rules[c.id] = cleanRule(base); }); return { rules: rules }; }
    var step = parseCount(o.step);
    if (typeof step !== 'number' || step < 1) return { error: 'Pas de répartition : entier ≥ 1 attendu.' };
    if (!UNIT_LABELS[o.unit]) return { error: 'Unité de répartition inconnue.' };
    if (base.kind === 'latest' || base.kind === 'ytd') return { error: 'Répartition impossible depuis « ' + describe(base) + ' » : partez de la date du reporting, d\'un décalage ou d\'une date précise.' };
    if (base.kind === 'offset' && base.n > 0 && base.unit !== o.unit) return { error: 'La règle de départ est en ' + UNIT_LABELS[base.unit][1] + ' : choisissez la même unité pour le pas.' };
    for (var i = 0; i < cells.length; i++) {
      var c = cells[i], k = o.order === 'asc' ? r.count - 1 - r.ranks[c.id] : r.ranks[c.id], rule;
      if (base.kind === 'fixed') {
        var d = parseDay(base.date), shifted = o.unit === 'days' ? addDays(d, -k * step) : shiftMonths(d, -k * step * (o.unit === 'years' ? 12 : 1));
        rule = { kind: 'fixed', date: iso(shifted) };
      } else {
        var n = (base.kind === 'offset' ? base.n : 0) + k * step;
        rule = n === 0 && base.kind === 'report' ? { kind: 'report' } : { kind: 'offset', n: n, unit: o.unit };
        if (typeof base.reference === 'string') rule.reference = base.reference;
      }
      var err = ruleError(rule);
      if (err) return { error: 'Cellule ' + (i + 1) + ' : ' + err };
      rules[c.id] = rule;
    }
    return { rules: rules };
  }

  // Only an explicit temporal rule without its own reference follows reportingDate.
  // Chart series use role=series and have no temporal refresh contract in Phase 5.
  function dependsOnReporting(binding) {
    var r = binding && binding.dateRule;
    return !!(binding && (binding.role === 'cell' || binding.role === 'series' && binding.performance) && binding.seriesId && r &&
      ['report', 'offset', 'ytd', 'latest'].indexOf(r.kind) !== -1);   // D2 : une ancienne `reference` n'exclut plus la règle de l'actualisation
  }
  function reportingTargets(project, allTemporal) {
    var out = [];
    function relevant(b) { return allTemporal ? !!(b && b.seriesId && b.dateRule &&
      (b.role === 'cell' || b.role === 'series' && b.performance)) : dependsOnReporting(b); }
    (project.slides || []).forEach(function (s) {
      (s.elements || []).forEach(function (e) {
        if (e.kind === 'text') {   // Phase 6 : valeurs DataLoader des textes, relues avec les tableaux (jamais périmées)
          var ids = {}, n = 0;
          (e.bindings || []).forEach(function (b) { ids[b.bindingId] = b; });
          ((e.content && e.content.paragraphs) || []).forEach(function (p) {
            p.runs.forEach(function (r) {
              if (!r.field) return;
              n += 1;
              var fb = r.field.bindingId && ids[r.field.bindingId];
              if (!relevant(fb)) return;
              out.push({ slideId: s.slideId, elementId: e.elementId, row: '@field', col: fb.bindingId, text: true,
                bindingId: fb.bindingId, seriesId: fb.seriesId, universeId: fb.universeId, dateRule: DM.utils.clone(fb.dateRule),
                performance: fb.performance ? DM.utils.clone(fb.performance) : undefined,
                label: (s.name || s.slideId) + ' / ' + (e.name || e.elementId) + ' / champ ' + n });
            });
          });
          return;
        }
        if (e.kind !== 'table') return;
        var byId = {};
        (e.bindings || []).forEach(function (b) { byId[b.bindingId] = b; });
        e.content.rows.forEach(function (r, ri) {
          e.content.columns.forEach(function (c, ci) {
            var cell = r.cells[c.columnKey], b = cell && byId[cell.bindingId || cell.formula && cell.formula.sourceBindingId];
            if (!relevant(b)) return;
            out.push({ slideId: s.slideId, elementId: e.elementId, row: r.rowKey, col: c.columnKey,
              bindingId: b.bindingId, seriesId: b.seriesId, universeId: b.universeId, dateRule: DM.utils.clone(b.dateRule),
              performance: b.performance ? DM.utils.clone(b.performance) : undefined,
              label: (s.name || s.slideId) + ' / ' + (e.name || e.elementId) + ' / L' + (ri + 1) + 'C' + (ci + 1) });
          });
        });
      });
    });
    return out;
  }
  function reportingSnapshot(project) {
    return JSON.stringify({ reportingDate: project.reportingDate || null, slides: project.slides });
  }

  /* P11-08 V154 (D1) : une règle dépend du PIT (date du jour Paris) si elle est relative. Date précise, ou période de graphique dont la FIN est
     fixe (`reference` chaîne d'une série de graphique, ou `end.kind === 'fixed'`), = indépendante du PIT. */
  function isRelativeRule(rule, chartPeriod) {
    if (!rule || typeof rule !== 'object' || ['report', 'offset', 'ytd', 'latest', 'calendar'].indexOf(rule.kind) === -1) return false;
    if (chartPeriod && typeof rule.reference === 'string' && (rule.kind === 'offset' || rule.kind === 'ytd')) return false;   // fin FIXE d'une période de série (P9-07) ; ailleurs `reference` hérité est inerte
    return !(rule.end && rule.end.kind === 'fixed');
  }
  /** Automatisations DataLoader relatives que `recalculation.run` n'actualise PAS (graphiques à séries, camemberts : leur contenu est relu par
      leur propre panneau). Tant qu'il en reste, une actualisation distante ne certifie jamais la présentation « entièrement actualisée ». */
  /* 08/12/2026 : série de graphique dont la FIN suit la date d'arrêté (période relative, ou début fixe sans fin fixe), enregistrée avec
     sa fréquence (contrat P12-16) : relue par l'actualisation globale du Workspace (recalculation.run, option chartPeriods), avec les
     mêmes règles que la sidebar Données (evaluateChart). */
  function isChartPeriodBinding(e, b) {
    return !!(e && e.kind === 'chart' && e.content && e.content.chartType !== 'scatter' && !e.content.benchmark
      && !(e.excelLink && typeof e.excelLink === 'object') && b && b.seriesId && b.role === 'series' && !b.performance
      && SAMPLINGS.indexOf(b.frequency) !== -1 && b.dateRule && ['offset', 'ytd', 'fixed'].indexOf(b.dateRule.kind) !== -1
      && (isRelativeRule(b.dateRule, true) || (b.dateRule.kind === 'fixed' && typeof b.dateRule.reference !== 'string'))   // début fixe, fin = date d'arrêté
      && (e.content.series || []).some(function (x) { return x && x.bindingId === b.bindingId; }));
  }
  function chartPeriodTargets(project) {
    var out = [];
    (project.slides || []).forEach(function (s) {
      (s.elements || []).forEach(function (e) {
        (e && e.bindings || []).forEach(function (b) {
          if (isChartPeriodBinding(e, b)) out.push({ kind: 'chart', slideId: s.slideId, elementId: e.elementId, bindingId: b.bindingId,
            seriesId: b.seriesId, dateRule: b.dateRule, frequency: b.frequency,
            label: (s.name || s.slideId) + ' / ' + (e.name || e.elementId) + (b.label ? ' / ' + b.label : '') });
        });
      });
    });
    return out;
  }
  function uncoveredAutomations(project, opts) {
    var out = [], periods = !!(opts && opts.chartPeriods);
    (project.slides || []).forEach(function (s) {
      (s.elements || []).forEach(function (e) {
        if (!e || e.kind === 'table' || e.kind === 'text' || (e.excelLink && typeof e.excelLink === 'object')) return;
        // P11-36 : un benchmark synthétique à période variable (suit le PIT) n'est pas actualisé par l'opération globale : actualisation PARTIELLE
        if (e.kind === 'chart' && e.content && e.content.benchmark && e.content.benchmark.period && e.content.benchmark.period.kind !== 'custom')
          out.push({ slideId: s.slideId, elementId: e.elementId, bindingId: null, kind: e.kind, label: (s.name || s.slideId) + ' / ' + (e.name || e.elementId) + ' / benchmark synthétique' });
        (e.bindings || []).forEach(function (b) {
          if (b && b.seriesId && isRelativeRule(b.dateRule, b.role === 'series' && !b.performance) && !(periods && isChartPeriodBinding(e, b)))
            out.push({ slideId: s.slideId, elementId: e.elementId, bindingId: b.bindingId, kind: e.kind,
              label: (s.name || s.slideId) + ' / ' + (e.name || e.elementId) + (b.label ? ' / ' + b.label : '') });
        });
      });
    });
    return out;
  }

  function eachTextDate(project, fn) {
    (project && project.slides || []).forEach(function (s) {
      (s.elements || []).forEach(function (e) {
        if (!e || e.kind !== 'text' || !e.content) return;
        (e.content.paragraphs || []).forEach(function (p) {
          (p.runs || []).forEach(function (r) {
            var f = r && r.field;
            if (f && f.format && f.format.kind === 'date' && f.dateRule) fn(f);
          });
        });
      });
    });
  }
  function countRelativeTextDates(project) {
    var n = 0;
    eachTextDate(project, function (f) { if (f.dateRule.kind !== 'fixed') n += 1; });
    return n;
  }
  function textDateErrors(project) {
    var n = 0;
    eachTextDate(project, function (f) {
      if (f.dateRule.kind === 'fixed') return;
      var q = requestedDate(f.dateRule);
      if (q.error) n += 1;
    });
    return n;
  }
  /** remote + cibles financières ou dates internes relatives → certificat. complete est faux si un graphique relatif
      n'est pas couvert ou si une date interne est incalculable. */
  function refreshCertification(remote, targetCount, openCount, relativeText, textErrors) {
    if (!remote || (!targetCount && !relativeText)) return null;
    return { complete: !openCount && !textErrors };
  }

  DM.tableData = {
    parisToday: parisToday, parisNow: parisNow, withAnchor: withAnchor, setPitAnchor: setPitAnchor, pitAnchor: pitAnchor, PIT_ANCHORS: PIT_ANCHORS,
    previousBusinessDay: previousBusinessDay, previousWeekClose: previousWeekClose, isMarketDay: isMarketDay, isFixedPit: isFixedPit, civilParis: civilParis, anchorLabel: anchorLabel, lastCompleteRefresh: lastCompleteRefresh, PIT_CONTRACT: PIT_CONTRACT,
    anchorToday: anchorToday, TOLERANCE_DAYS: TOLERANCE_DAYS, POINTS_LIMIT: POINTS_LIMIT, MAX_N: MAX_N,
    parseDay: parseDay, frDate: frDate, shiftMonths: function (v, n) { var d = parseDay(v); return d ? iso(shiftMonths(d, n)) : null; },
    ruleError: ruleError, parseCount: parseCount, cleanRule: cleanRule, referenceOf: referenceOf,
    requestedDate: requestedDate, requestedFrom: requestedFrom, normalizePoints: normalizePoints, observe: observe, resolve: resolve,
    describe: describe, ranks: ranks, distribute: distribute, tolerance: tolerance,
    dependsOnReporting: dependsOnReporting, reportingTargets: reportingTargets, reportingSnapshot: reportingSnapshot,
    isRelativeRule: isRelativeRule, uncoveredAutomations: uncoveredAutomations, chartPeriodTargets: chartPeriodTargets, isChartPeriodBinding: isChartPeriodBinding,
    countRelativeTextDates: countRelativeTextDates, textDateErrors: textDateErrors, refreshCertification: refreshCertification,
    periodError: periodError, chartPeriod: chartPeriod, samplePoints: samplePoints, SAMPLINGS: SAMPLINGS, periodPoints: periodPoints, describePeriod: describePeriod   // P9-07
  };
})(window.DeckMaker = window.DeckMaker || {});
