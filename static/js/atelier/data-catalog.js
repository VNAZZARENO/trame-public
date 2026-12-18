/* =============================================================================
   DECK MAKER — LOT C — PAGE 3 « CHOIX DATA » (TASKS 10 et 11)
   -----------------------------------------------------------------------------
   Fichier  : 04_CATALOGUE/data-catalog.js
   Contrat  : 00_CONTRATS/UI_CONTRACTS.md (poc-1) § 4.5, § 5.9, § 5.10, § 8.3, § 9.4, § 11
   Publie   : DeckMaker.catalog.mount(root, { universes, series, context })
                → { setContext(BindingContext|null), destroy() }
   Dépend   : contrats.js, static/css/atelier/data-catalog.css (Trame)

   Fonctions :
   - TASK 10 : en-tête, bandeau de synthèse, tableau des 13 univers (nom,
     description, nombre de séries, dernière MAJ, START, END, statut, dépliage),
     séries de chaque univers ;
   - TASK 11 : recherche texte (défaut) / regex (opt-in) sur ticker, nom,
     description ; filtres univers / statut / fréquence / unité ; compteur ;
     surlignage ; sélection d'une série ; aperçu des métadonnées ; confirmation.

   Le module ne modifie JAMAIS le Workspace : « Confirmer » émet l'intention
   dm:catalog:series-chosen { seriesId, universeId, context } ; « Annuler »
   émet dm:catalog:cancel { context }. Sans intégrateur (page isolée), un
   message explicite « Connexion prévue ultérieurement » est affiché.
   Le module ne lit jamais DeckMaker.demo : les données arrivent par mount().

   TASK 06 (recherche avancée) :
   - une seule recherche, 500 ms après la dernière frappe (Entrée : tout de suite) ;
     tant qu'elle n'est pas appliquée, la liste est signalée « en attente » et
     toute action qui la recalcule (filtre, tri…) part de la saisie visible ;
   - regex évaluée dans un Worker interrompu au-delà de 1,5 s (ReDoS) ; erreur
     (syntaxe, longueur, motif imbriqué, coût) affichée comme « Recherche non
     appliquée », jamais comme une liste ; repli synchrone si Worker refusé ;
   - filtres cumulables (univers, champ, fréquences, unité, statut de l'univers),
     comptes à facettes, filtres actifs retirables un par un ;
   - classement : ticker exact, exacte (mots entiers dans un même champ),
     partielle, synonyme validé (mount({ synonyms }) — liste vide par défaut),
     mot proche (pluriel), approchée (fautes de frappe). Mots proches et
     approximations : jamais sur un ticker ni un nombre, toujours signalés,
     jamais sélectionnés automatiquement.
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts;
  var U = DM.utils;
  if (!C || !U) {
    throw new Error('[DeckMaker:catalog] contrats.js doit être chargé avant data-catalog.js');
  }
  var M = C.MESSAGES;
  var E = C.ERROR_CODES;
  var MODULE = 'catalog';
  var SEARCH_DELAY_MS = 500;    // une seule recherche, 500 ms après la dernière frappe (TASK 06)
  var FIELD_SCAN_MAX = 256;     // caractères examinés par champ
  var MAX_MARKS = 20;           // surlignages par champ
  var MAX_ROWS = 300;           // séries affichées par univers déplié (un univers réel en compte des milliers)
  var REGEX_TIME_BUDGET_MS = 1500;   // au-delà, la regex est interrompue (Worker terminé) et signalée comme trop coûteuse
  var WORD_SPLIT = /[^\p{L}\p{N}_]+/u;
  var MAX_SYNONYM_ALTERNATIVES = 32; // saisies de remplacement examinées par recherche (une substitution chacune)
  var MAX_BROAD_TOKENS = 6;          // au-delà, ni mots proches ni approximations (coût et bruit)

  /* Classement des correspondances (texte) : plus petit = plus sûr. Une correspondance par
     synonyme, mot proche ou approximation n'est JAMAIS présentée comme exacte. */
  var KIND = { TICKER: 0, EXACT: 1, PARTIAL: 2, SYNONYM: 3, SIMILAR: 4, APPROX: 5 };
  var KIND_BADGES = {
    0: { text: 'Ticker exact', tone: 'exact', title: 'Ticker identique à la saisie' },
    1: { text: 'Exacte', tone: 'exact', title: 'Chaque mot saisi figure en entier' },
    3: { text: 'Synonyme', tone: 'synonym', title: 'Trouvée grâce à un synonyme validé' },
    4: { text: 'Mot proche', tone: 'similar', title: 'Trouvée par une variante du mot (pluriel → singulier)' },
    5: { text: 'Approchée', tone: 'approx', title: 'Correspondance approchée (faute de frappe tolérée) : à vérifier' }
  };
  var TOAST_MS = 4500;
  /* Quantificateur appliqué à un groupe qui contient lui-même un quantificateur : (a+)+, (\w*){2,}… */
  var NESTED_QUANTIFIER = /\((?:[^()\\]|\\.)*(?:[+*]|\{\d+,?\d*\})(?:[^()\\]|\\.)*\)(?:[+*]|\{\d+,?\d*\})/;

  var FIELDS = [
    { key: 'ticker', label: 'Ticker' },
    { key: 'label', label: 'Nom' },
    { key: 'description', label: 'Description' },
    { key: 'field', label: 'Champ' },
    { key: 'universeId', label: 'Univers' }
  ];
  var STATUS_TONES = { up_to_date: 'success', stale: 'warning', error: 'danger', unknown: 'neutral' };
  var STATUS_ORDER = { up_to_date: 0, stale: 1, error: 2, unknown: 3 };
  var STATUS_COUNT_LABELS = { up_to_date: ['à jour', 'à jour'], stale: ['en retard', 'en retard'], error: ['erreur', 'erreurs'], unknown: ['inconnu', 'inconnus'] };
  var SORTABLE = {
    universeId: { label: 'Univers', type: 'text' },
    seriesCount: { label: 'Séries', type: 'number' },
    lastUpdateAt: { label: 'Dernière mise à jour', type: 'date' },
    coverageStart: { label: 'Début', type: 'date' },
    coverageEnd: { label: 'Fin', type: 'date' },
    updateStatus: { label: 'Statut', type: 'status' }
  };

  var ICONS = {
    search: '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    chevron: '<path d="M9 6l6 6-6 6"/>',
    back: '<path d="M15 6l-6 6 6 6"/>',
    swap: '<path d="M4.5 8.5h14l-3.5-3.5"/><path d="M19.5 15.5h-14l3.5 3.5"/>',
    database: '<ellipse cx="12" cy="6" rx="7" ry="2.5"/><path d="M5 6v12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5V6M5 12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5"/>',
    layers: '<path d="M12 4l8.5 4.5L12 13 3.5 8.5z"/><path d="M3.5 12.5L12 17l8.5-4.5M3.5 16.5L12 21l8.5-4.5"/>',
    clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    calendar: '<rect x="4" y="5.5" width="16" height="14.5" rx="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>',
    pulse: '<path d="M3.5 12h4l2.5-6 4 12 2.5-6h4"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
    warning: '<path d="M12 4.5l8.5 15h-17z"/><path d="M12 10.5v4M12 17h.01"/>',
    question: '<circle cx="12" cy="12" r="8.5"/><path d="M9.6 9.5a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.4M12 16.8h.01"/>',
    info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8h.01"/>',
    filter: '<path d="M4 5.5h16l-6.2 7.3v5.4l-3.6 1.8v-7.2z"/>',
    sort: '<path d="M8 9.5l4-4 4 4M8 14.5l4 4 4-4"/>',
    sortAsc: '<path d="M8 13.5l4-4 4 4"/>',
    sortDesc: '<path d="M8 10.5l4 4 4-4"/>',
    cursor: '<path d="M6 4l12 7-5.5 1.5L10 18z"/>',
    arrowRight: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>'
  };
  var STATUS_ICONS = { up_to_date: 'check', stale: 'clock', error: 'warning', unknown: 'question' };
  /* Actions qui recalculent la liste : une saisie encore temporisée est appliquée d'abord. */
  var FLUSHING_ACTIONS = ['toggle-universe', 'toggle-status', 'reset-filters', 'clear-filter', 'sort', 'expand-all', 'collapse-all', 'show-more', 'show-current'];

  /* Filtres à liste déroulante, construits sur les champs réellement fournis par le catalogue
     (trame/donnees.py). '__none' = valeur non renseignée. Une liste dont aucune série n'a de
     valeur renseignée (ex. l'unité, toujours vide côté DataLoader) n'est pas proposée. */
  var NONE = '__none';
  function meta(s) { return s.metadata || {}; }
  /* Trame : libellés des étiquettes d'univers (thèmes), renseignés au montage depuis universes[].labels. */
  var LABEL_TEXT = {};
  function freqText(k) { return k === NONE ? 'Non renseignée' : C.FREQUENCY_LABELS[k] || k; }
  var SELECT_FILTERS = [
    { key: 'universeId', label: 'Univers', all: 'Tous les univers', value: function (s) { return s.universeId; }, text: function (k) { return k; } },
    { key: 'field', label: 'Champ', all: 'Tous les champs', value: function (s) { return s.field || NONE; }, text: function (k) { return k === NONE ? 'Non renseigné' : k; } },
    { key: 'frequency', label: 'Fréquence MAJ', all: 'Toutes fréquences MAJ', value: function (s) { return meta(s).updateFrequency || NONE; }, text: freqText },
    { key: 'observation', label: 'Fréquence d\'observation', all: 'Toutes fréq. d\'observation', value: function (s) { return meta(s).observationFrequency || NONE; }, text: freqText },
    { key: 'unit', label: 'Unité', all: 'Toutes unités', value: function (s) { return meta(s).unit || NONE; }, text: function (k) { return k === NONE ? 'Non renseignée' : C.UNIT_LABELS[k] || k; } },
    { key: 'label', label: 'Thème', all: 'Tous les thèmes', multi: true,
      values: function (s) { return s.universeLabels && s.universeLabels.length ? s.universeLabels : [NONE]; },
      text: function (k) { return k === NONE ? 'Sans thème' : LABEL_TEXT[k] || k; } }
  ];
  /* Trame : un filtre `multi` (étiquettes) donne plusieurs valeurs par série ; la série passe si l'une est choisie. */
  function valuesOf(d, s) { return d.multi ? d.values(s) : [d.value(s)]; }
  var FREQ_ORDER = ['daily', 'weekly', 'monthly', 'quarterly', 'semiannual', 'annual', 'irregular'];
  function statusValue(s) { return statusKey(meta(s).dataStatus); }
  function emptyFilters(hideEmpty) {
    var f = { statuses: [], hideEmpty: !!hideEmpty };
    SELECT_FILTERS.forEach(function (d) { f[d.key] = ''; });
    return f;
  }

  /* --- Aides DOM ------------------------------------------------------------------ */
  function h(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v === null || v === undefined || v === false) return;
        if (k === 'className') node.className = v;
        else if (k === 'text') node.textContent = v;
        else if (k === 'hidden') node.hidden = true;
        else node.setAttribute(k, v === true ? '' : String(v));
      });
    }
    append(node, children);
    return node;
  }
  function append(node, children) {
    if (children === null || children === undefined) return;
    (Array.isArray(children) ? children : [children]).forEach(function (c) {
      if (c === null || c === undefined || c === false) return;
      node.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    });
  }
  /** Icône SVG statique (jamais de contenu utilisateur dans innerHTML). */
  function icon(name, extraClass) {
    var span = document.createElement('span');
    span.className = 'dm-catalog-icon' + (extraClass ? ' ' + extraClass : '');
    span.setAttribute('aria-hidden', 'true');
    span.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
      'stroke-linecap="round" stroke-linejoin="round" focusable="false">' + (ICONS[name] || '') + '</svg>';
    return span;
  }
  /** Minuscules, sans accents, ligatures d\u00e9pli\u00e9es (\u0153 \u2192 oe), apostrophes typographiques unifi\u00e9es. */
  function normalize(s) {
    return String(s === null || s === undefined ? '' : s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/\u0153/g, 'oe').replace(/\u00e6/g, 'ae').replace(/\u00df/g, 'ss').replace(/[\u2018\u2019\u02bc`]/g, '\'');
  }

  /**
   * Version normalis\u00e9e d'un texte + correspondance de chaque caract\u00e8re normalis\u00e9 vers sa position
   * d'origine : permet de surligner \u00ab Soci\u00e9t\u00e9 \u00bb pour la saisie \u00ab societe \u00bb (accents, ligatures).
   */
  function normMap(text) {
    var norm = '', start = [], end = [], pos = 0;
    Array.from(text).forEach(function (ch) {
      var n = normalize(ch);
      for (var k = 0; k < n.length; k++) { norm += n[k]; start.push(pos); end.push(pos + ch.length); }
      pos += ch.length;
    });
    return { norm: norm, start: start, end: end };
  }

  /** Mots d'un texte normalis\u00e9, sous la forme \u00ab \u2423mot1\u2423mot2\u2423 \u00bb (test de mot entier par indexOf). */
  function wordString(n) {
    return ' ' + n.split(WORD_SPLIT).filter(Boolean).join(' ') + ' ';
  }

  /* Synonymes : groupes d'\u00e9quivalence { saisie \u2194 autre forme }. N'y figurent que des \u00e9quivalences
     VALID\u00c9ES par le m\u00e9tier : aucune n'est invent\u00e9e ici. Liste vide par d\u00e9faut ; l'int\u00e9grateur la
     fournit par mount({ synonyms: [['terme', 'autre terme'], \u2026] }). */
  var DEFAULT_SYNONYMS = [];

  /** Normalise et contr\u00f4le les groupes de synonymes ; un groupe incoh\u00e9rent est \u00e9cart\u00e9 (jamais devin\u00e9). */
  function compileSynonyms(groups) {
    var seen = {}, out = [], rejected = [];
    (Array.isArray(groups) ? groups : []).forEach(function (g, gi) {
      if (!Array.isArray(g)) { rejected.push({ index: gi, reason: 'groupe non tableau' }); return; }
      var terms = [], bad = null;
      g.forEach(function (t) {
        var n = typeof t === 'string' ? normalize(t).replace(/\s+/g, ' ').trim() : '';
        if (!n) { bad = 'terme vide ou non textuel'; return; }
        if (terms.indexOf(n) === -1) terms.push(n);
      });
      if (!bad && terms.length < 2) bad = 'moins de deux termes distincts';
      if (!bad && terms.some(function (t) { return seen[t]; })) bad = 'terme d\u00e9j\u00e0 pr\u00e9sent dans un autre groupe';
      if (bad) { rejected.push({ index: gi, reason: bad }); return; }
      terms.forEach(function (t) { seen[t] = true; });
      out.push(terms.map(function (t) { return t.split(' '); }));
    });
    return { groups: out, rejected: rejected };
  }

  /** Position de la suite de mots `seq` dans `tokens`, ou -1. */
  function indexOfSeq(tokens, seq) {
    for (var i = 0; i + seq.length <= tokens.length; i++) {
      var ok = true;
      for (var k = 0; k < seq.length && ok; k++) ok = tokens[i + k] === seq[k];
      if (ok) return i;
    }
    return -1;
  }

  /**
   * Distance d'\u00e9dition avec transpositions (Damerau-Levenshtein restreinte), interrompue d\u00e8s
   * qu'elle d\u00e9passe `max` : renvoie alors max + 1.
   */
  function editDistance(a, b, max) {
    var n = a.length, m = b.length, i, j;
    if (Math.abs(n - m) > max) return max + 1;
    var prev2 = null, prev = [], cur;
    for (j = 0; j <= m; j++) prev[j] = j;
    for (i = 1; i <= n; i++) {
      cur = [i];
      var rowMin = i;
      for (j = 1; j <= m; j++) {
        var v = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) v = Math.min(v, prev2[j - 2] + 1);
        cur[j] = v;
        if (v < rowMin) rowMin = v;
      }
      if (rowMin > max) return max + 1;
      prev2 = prev;
      prev = cur;
    }
    return prev[m];
  }

  /** \u00c9cart tol\u00e9r\u00e9 : aucun sous 4 lettres, 1 jusqu'\u00e0 7 lettres, 2 au-del\u00e0. */
  function fuzzyBudget(tok) {
    return tok.length < 4 ? 0 : tok.length < 8 ? 1 : 2;
  }

  /** \u00ab Mot proche \u00bb : pluriel simple \u2192 singulier (\u2265 5 lettres, sans chiffre, pas de \u00ab ss \u00bb). */
  function singular(tok) {
    return tok.length >= 5 && !/\d/.test(tok) && /[a-z]s$/.test(tok) && !/ss$/.test(tok) ? tok.slice(0, -1) : null;
  }
  function plural(n, one, many) { return n + ' ' + (n > 1 ? many : one); }
  function statusKey(s) { return C.DATA_STATUSES.indexOf(s) !== -1 ? s : 'unknown'; }
  function statusBadge(status, extra) {
    var key = statusKey(status);
    var tone = STATUS_TONES[key];
    return h('span', {
      className: 'dm-ui-badge dm-catalog-status' + (tone === 'neutral' ? '' : ' dm-ui-badge--' + tone) + (extra ? ' ' + extra : ''),
      title: 'Statut de mise à jour de l\'univers dans le DataLoader'
    }, [icon(STATUS_ICONS[key], 'dm-catalog-icon--xs'), U.formatDataStatus(key)]);
  }
  function missingAware(text, missing) {
    return h('span', { className: missing ? 'dm-catalog-missing' : null, text: text });
  }
  function unitLabel(md) {
    var parts = [];
    parts.push(md && md.unit ? (C.UNIT_LABELS[md.unit] || md.unit) : M.missingValue);
    if (md && md.currency) parts.push(md.currency);
    return parts.join(' · ');
  }
  function formatSample(value, s) {
    var md = s.metadata || {};
    if (md.unit === 'percent') return U.formatNumber(value, { kind: 'percent', decimals: 2 });
    if (md.unit === 'bps') return U.formatNumber(value, { kind: 'bps', decimals: 0 });
    if (md.unit === 'amount' && md.currency) return U.formatNumber(value, { kind: 'currency', decimals: 0, currency: md.currency });
    return U.formatNumber(value, { kind: 'number', decimals: 2 });
  }

  /* --- Recherche : construction du « matcher » -------------------------------------- */

  /**
   * @returns {Result<null|{test(text):boolean, ranges(text):[start,end][]}>}
   * null = aucune recherche active.
   */
  function buildMatcher(query, regexMode) {
    var q = String(query || '');
    if (!q.trim()) return U.ok(null);
    if (regexMode) {
      if (q.length > C.LIMITS.regexMaxLength) {
        return U.fail(E.REGEX_TOO_LONG, 'Expression trop longue : ' + q.length + ' caractères (maximum ' + C.LIMITS.regexMaxLength + ').', { length: q.length });
      }
      if (NESTED_QUANTIFIER.test(q)) {
        return U.fail(E.REGEX_INVALID, 'Motif refusé : quantificateurs imbriqués (ex. « (a+)+ »), potentiellement très coûteux. Simplifiez l\'expression.', { reason: 'nested-quantifier' });
      }
      var re;
      try {
        re = new RegExp(q, 'i');
      } catch (e) {
        var detail = String(e && e.message || '').replace(/^.*?:\s*\/.*\/[a-z]*:\s*/i, '');
        return U.fail(E.REGEX_INVALID, 'Expression régulière invalide' + (detail ? ' — ' + detail : '') + '.', { native: String(e && e.message) });
      }
      return U.ok({
        mode: 'regex',
        pattern: q,
        matches: null,       // Uint8Array par série (index du catalogue), rempli par le Worker ou en repli synchrone
        test: function (text) { return re.test(text.slice(0, FIELD_SCAN_MAX)); },
        ranges: function (text) {
          var out = [];
          var g = new RegExp(q, 'gi');
          var t = text.slice(0, FIELD_SCAN_MAX);
          var m;
          while (out.length < MAX_MARKS && (m = g.exec(t)) !== null) {
            if (m[0].length === 0) { g.lastIndex += 1; continue; }
            out.push([m.index, m.index + m[0].length]);
          }
          return out;
        }
      });
    }
    var compact = normalize(q).replace(/\s+/g, ' ').trim();
    var matcher = {
      mode: 'text',
      tokens: compact.split(' '),
      compact: compact,
      kinds: null,          // Int8Array par série : KIND.*, ou -1 si la série ne correspond pas
      reasons: null,        // index de série → explication (synonyme, mot proche, approximation)
      terms: [],            // termes normalisés à surligner
      ranges: function (text) { return termRanges(text, matcher.terms); }
    };
    return U.ok(matcher);
  }

  /** Plages (dans le texte d'origine) des termes normalisés trouvés, accents et ligatures compris. */
  function termRanges(text, terms) {
    var t = text.slice(0, FIELD_SCAN_MAX);
    var m = normMap(t);
    var out = [];
    terms.forEach(function (term) {
      if (!term) return;
      var from = 0, i;
      while (out.length < MAX_MARKS && (i = m.norm.indexOf(term, from)) !== -1) {
        out.push([m.start[i], m.end[i + term.length - 1]]);
        from = i + term.length;
      }
    });
    return mergeRanges(out);
  }

  /**
   * Code du Worker des regex (sérialisé via toString, jamais exécuté dans la page).
   * Le moteur regex du navigateur ne peut pas être interrompu : seul un Worker que l'on termine
   * au-delà du budget protège l'interface d'un retour arrière catastrophique, ex. ^(a|aa)+$.
   */
  function regexWorkerMain() {
    var rows = [];
    self.onmessage = function (e) {
      var m = e.data;
      if (m.type === 'rows') { rows = m.rows; return; }
      var t0 = Date.now(), out = [], re;
      try { re = new RegExp(m.pattern, 'i'); } catch (err) { self.postMessage({ seq: m.seq, error: String(err && err.message) }); return; }
      for (var i = 0; i < rows.length; i++) {
        for (var f = 0; f < m.fields.length; f++) {
          if (re.test(rows[i][m.fields[f]])) { out.push(i); break; }
        }
      }
      self.postMessage({ seq: m.seq, matches: out, ms: Date.now() - t0 });
    };
  }

  function mergeRanges(ranges) {
    ranges.sort(function (a, b) { return a[0] - b[0]; });
    var out = [];
    ranges.forEach(function (r) {
      var last = out[out.length - 1];
      if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1]);
      else out.push([r[0], r[1]]);
    });
    return out;
  }

  /** Texte avec surlignage : nœuds texte + <mark> (aucun innerHTML). */
  function highlighted(text, ranges) {
    var frag = document.createDocumentFragment();
    var pos = 0;
    (ranges || []).forEach(function (r) {
      if (r[0] > pos) frag.appendChild(document.createTextNode(text.slice(pos, r[0])));
      frag.appendChild(h('mark', { className: 'dm-catalog-mark', text: text.slice(r[0], r[1]) }));
      pos = r[1];
    });
    if (pos < text.length) frag.appendChild(document.createTextNode(text.slice(pos)));
    return frag;
  }

  /* =============================================================================
     MONTAGE
     ========================================================================== */

  /**
   * @param {HTMLElement} rootElement
   * @param {{universes:Universe[], series:Series[], context:BindingContext|null}} options
   * @returns {{setContext:function(BindingContext|null):void, destroy:function():void}}
   */
  function mount(rootElement, options) {
    if (!rootElement || rootElement.nodeType !== 1) {
      throw new Error('[DeckMaker:catalog] mount : élément racine invalide.');
    }
    var opts = options || {};
    var state = {
      universes: Array.isArray(opts.universes) ? U.clone(opts.universes) : [],
      series: Array.isArray(opts.series) ? U.clone(opts.series) : [],
      context: opts.context ? U.clone(opts.context) : null,
      chrome: opts.chrome === 'none' ? 'none' : 'standalone',   // 'none' : l'hôte fournit l'en-tête (page Données)
      closeLabel: typeof opts.closeLabel === 'string' && opts.closeLabel ? opts.closeLabel : 'Retour au Workspace',
      loadPoints: typeof opts.loadPoints === 'function' ? opts.loadPoints : null,
      onSearch: typeof opts.onSearch === 'function' ? opts.onSearch : null,   // trace des recherches exécutées
      pointsPending: {},
      query: '',             // saisie courante (le champ)
      appliedQuery: '',      // saisie réellement appliquée aux résultats
      searchSeq: 0,          // numéro de la dernière recherche lancée : écarte toute réponse obsolète
      regexBudgetMs: typeof opts.regexTimeBudgetMs === 'number' && opts.regexTimeBudgetMs > 0 ? opts.regexTimeBudgetMs : REGEX_TIME_BUDGET_MS,
      regexRun: null,        // { seq, matcher, startedAt } : regex en cours d'évaluation dans le Worker
      worker: null,          // Worker des regex (créé à la demande, terminé si le budget est dépassé)
      workerUnavailable: false,
      regex: false,
      broad: true,           // mots proches et fautes de frappe (jamais sur les tickers)
      synonyms: compileSynonyms(Array.isArray(opts.synonyms) ? opts.synonyms : DEFAULT_SYNONYMS),
      fields: { ticker: true, label: true, description: true, field: true, universeId: true },
      filters: emptyFilters(false),
      sort: { key: 'universeId', dir: 'asc', custom: false },
      expanded: {},          // univers dépliés (hors recherche)
      collapsedActive: {},   // univers repliés manuellement pendant une recherche
      rowLimits: {},         // séries affichées par univers au-delà de MAX_ROWS (« Afficher 300 de plus »)
      navKey: null,          // ligne de la liste active pour le clavier (data-dm-focus-key)
      selectedSeriesId: null,
      matcher: null,
      searchError: null,
      notice: null,          // retour de « Confirmer » (aperçu)
      destroyed: false,
      timers: { search: null, toast: null, regex: null }
    };
    state.universes.forEach(function (u) { (u.labels || []).forEach(function (l) { LABEL_TEXT[l.id] = l.libelle; }); });
    var N = DM.catalogNavigation;
    var navigation = { data: { universes: state.universes, series: state.series, classification: opts.classification, sync: opts.sync },
      query: '', applied: '', status: 'ready' };
    var navigationSet = null;
    var basket = DM.catalogSeries ? DM.catalogSeries.create(state.context ? 1 : Infinity) : null;
    var groupLimit = MAX_ROWS;
    var index = buildIndex();
    var dom = {};
    if (state.synonyms.rejected.length && window.console) {
      console.warn('[DeckMaker:catalog] Groupes de synonymes écartés :', state.synonyms.rejected);
    }

    rootElement.textContent = '';
    rootElement.classList.add('dm-catalog-root');
    buildSkeleton();

    var onRootClick = guard(handleClick);
    var onRootInput = guard(handleInput);
    var onRootChange = guard(handleChange);
    var onRootKeydown = guard(handleKeydown);
    var onDocKeydown = guard(function (ev) {
      if (ev.key !== '/' || ev.ctrlKey || ev.metaKey || ev.altKey) return;
      var t = ev.target;
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)) return;
      ev.preventDefault();
      dom.search.focus();
    });
    rootElement.addEventListener('click', onRootClick);
    rootElement.addEventListener('input', onRootInput);
    rootElement.addEventListener('change', onRootChange);
    rootElement.addEventListener('keydown', onRootKeydown);
    document.addEventListener('keydown', onDocKeydown);

    var reloadSeq = 0;   // V228 : initialisée AVANT le return (sinon ++undefined = NaN et le statut « Synchronisation… » ne se réinitialise jamais)
    renderAll();

    return {
      /** Change la liaison ciblée (ou null = consultation libre) sans remonter la page. */
      setContext: function (ctx) {
        if (state.destroyed) return;
        try {
          state.context = ctx ? U.clone(ctx) : null;
          state.notice = null;
          renderContext();
          renderTable();
          renderPreview();
        } catch (e) { fatal(e); }
      },
      setData: replaceData,
      refresh: reloadCatalogue,
      destroy: function () {
        if (state.destroyed) return;
        state.destroyed = true;
        clearTimeout(state.timers.search);
        clearTimeout(state.timers.toast);
        stopRegexRun(true);
        rootElement.removeEventListener('click', onRootClick);
        rootElement.removeEventListener('input', onRootInput);
        rootElement.removeEventListener('change', onRootChange);
        rootElement.removeEventListener('keydown', onRootKeydown);
        document.removeEventListener('keydown', onDocKeydown);
        rootElement.textContent = '';
        rootElement.classList.remove('dm-catalog-root');
      }
    };

    /* --- Données ---------------------------------------------------------------------- */

    function replaceData(data) {
      if (state.destroyed) return;
      stopRegexRun(true);
      state.universes = U.clone(data.universes); state.series = U.clone(data.series);
      if (basket) DM.catalogSeries.reconcile(basket, data);
      navigation.data = { universes: state.universes, series: state.series, classification: data.classification, sync: data.sync };
      navigation.status = 'ready';
      index = buildIndex();
      if (!index.seriesById[state.selectedSeriesId]) state.selectedSeriesId = null;
      if (basket) state.selectedSeriesId = Array.from(basket.selected.keys())[0] || null;
      applySearch(); renderAll();
    }
    function reloadCatalogue() {
      if (!opts.reload) return Promise.reject(new Error('Actualisation indisponible.'));
      var token = ++reloadSeq;
      navigation.status = 'loading'; renderTable();
      return Promise.resolve().then(opts.reload).then(function (data) {
        if (token !== reloadSeq || state.destroyed) return data;
        replaceData(data); return data;
      }, function (error) {
        if (token !== reloadSeq || state.destroyed) throw error;
        navigation.status = 'ready'; renderTable(); throw error;
      });
    }

    function fieldText(s, field) {
      if (field.key !== 'universeId') return String(s[field.key] || '');
      var u = state.universes.find(function (v) { return v.universeId === s.universeId; });
      return s.universeId + ' ' + (u && u.label || '');
    }

    function buildIndex() {
      var byId = {}, byUniverse = {}, pos = {};
      state.universes.forEach(function (u) { byUniverse[u.universeId] = []; });
      state.series.forEach(function (s, i) {
        byId[s.seriesId] = s;
        pos[s.seriesId] = i;
        if (byUniverse[s.universeId]) byUniverse[s.universeId].push(s);
      });
      return { seriesById: byId, byUniverse: byUniverse, pos: pos };
    }

    function guard(fn) { return function (ev) { try { fn(ev); } catch (e) { fatal(e); } }; }
    function fatal(e) {
      U.reportError(MODULE, { code: E.UNKNOWN, message: M.unexpectedError, details: String(e && e.message || e) });
      toast(M.unexpectedError, 'danger');
    }

    function filtersActive() {
      var f = state.filters;
      return !!(f.statuses.length || SELECT_FILTERS.some(function (d) { return f[d.key]; }));
    }
    function activeFilterCount() {
      return (state.filters.statuses.length ? 1 : 0) + SELECT_FILTERS.filter(function (d) { return state.filters[d.key]; }).length;
    }
    function searchActive() { return !!state.matcher; }
    function anyActive() { return searchActive() || filtersActive(); }

    /** Vrai si la série passe tous les filtres, sauf éventuellement la dimension `except` (comptes à facettes). */
    function filtersPass(s, except) {
      var f = state.filters;
      for (var i = 0; i < SELECT_FILTERS.length; i++) {
        var d = SELECT_FILTERS[i];
        if (d.key !== except && f[d.key] && valuesOf(d, s).indexOf(f[d.key]) === -1) return false;
      }
      return except === 'statuses' || !f.statuses.length || f.statuses.indexOf(statusValue(s)) !== -1;
    }

    function seriesMatches(s) {
      return (!navigationSet || navigationSet.has(s.seriesId)) && filtersPass(s, null) && searchMatches(s);
    }

    function searchMatches(s) {
      if (!state.matcher) return true;
      var i = index.pos[s.seriesId];
      return state.matcher.mode === 'regex' ? state.matcher.matches[i] === 1 : state.matcher.kinds[i] >= 0;
    }

    /** Type de correspondance d'une série pour la recherche texte appliquée (null hors recherche texte). */
    function matchKind(s) {
      return state.matcher && state.matcher.mode === 'text' ? state.matcher.kinds[index.pos[s.seriesId]] : null;
    }

    /* --- Recherche texte : index normalisé, classement, synonymes, mots proches ------------ */

    /** Champs normalisés (une fois pour toutes) : la saisie n'est plus re-normalisée série par série. */
    function textIndex() {
      if (!index.text) {
        index.text = state.series.map(function (s) {
          var f = FIELDS.map(function (fd) { return normalize(fieldText(s, fd).slice(0, FIELD_SCAN_MAX)); });
          return { f: f, w: f.map(wordString), ticker: f[0].replace(/\s+/g, ' ').trim() };
        });
      }
      return index.text;
    }

    /** KIND.EXACT (mot entier), KIND.PARTIAL (morceau de mot) ou -1, dans les champs `fields`. */
    function directKind(entry, tok, fields) {
      var best = -1;
      for (var k = 0; k < fields.length; k++) {
        var fi = fields[k];
        if (entry.w[fi].indexOf(' ' + tok + ' ') !== -1) return KIND.EXACT;
        if (best < 0 && entry.f[fi].indexOf(tok) !== -1) best = KIND.PARTIAL;
      }
      return best;
    }

    /** Saisies de remplacement par les synonymes validés (une substitution par saisie). */
    function synonymAlternatives(tokens) {
      var out = [];
      state.synonyms.groups.forEach(function (group) {
        group.forEach(function (term) {
          var at = indexOfSeq(tokens, term);
          if (at < 0) return;
          group.forEach(function (other) {
            if (other === term || out.length >= MAX_SYNONYM_ALTERNATIVES) return;
            out.push({
              tokens: tokens.slice(0, at).concat(other, tokens.slice(at + term.length)),
              added: other,
              reason: 'Synonyme validé : « ' + term.join(' ') + ' » ↔ « ' + other.join(' ') + ' »'
            });
          });
        });
      });
      return out;
    }

    /**
     * Évalue la recherche texte sur tout le catalogue, une fois par recherche. Chaque mot saisi doit
     * correspondre (dans au moins un champ choisi) ; la série prend le type de son mot le moins sûr.
     * Synonymes, mots proches et approximations ne servent que si la correspondance directe échoue,
     * et jamais sur le ticker : un ticker voisin n'est jamais proposé comme celui saisi.
     */
    function evaluateText(matcher) {
      var entries = textIndex();
      var fields = activeFieldIndexes();
      var tickerOn = fields.indexOf(0) !== -1;
      var fieldMask = fields.reduce(function (m, f) { return m | (1 << f); }, 0);
      var nameFields = fields.filter(function (f) { return f !== 0; });
      var tokens = matcher.tokens;
      var alts = synonymAlternatives(tokens);
      var broad = state.broad && tokens.length <= MAX_BROAD_TOKENS;
      var broadForms = broad ? tokens.map(function (t) {
        var stem = singular(t);
        return { stem: stem && !vocabulary().tickerWords[stem] ? stem : null, fuzzy: fuzzyLookup(t) };
      }) : null;
      var kinds = new Int8Array(entries.length).fill(-1);
      var reasons = {};
      var terms = tokens.slice();
      for (var i = 0; i < entries.length; i++) {
        var e = entries[i];
        if (tickerOn && e.ticker === matcher.compact) { kinds[i] = KIND.TICKER; continue; }
        // « Exacte » : tous les mots en entier dans UN MÊME champ (sinon un ticker voisin cité dans
        // une description passerait pour exact) ; à défaut, chaque mot présent quelque part = partielle.
        var wholeMask = fieldMask, missing = null;
        for (var t = 0; t < tokens.length; t++) {
          var tok0 = tokens[t], tokMask = 0, found = false;
          for (var q = 0; q < fields.length; q++) {
            var fi = fields[q];
            if (e.w[fi].indexOf(' ' + tok0 + ' ') !== -1) { tokMask |= 1 << fi; found = true; }
            else if (!found && e.f[fi].indexOf(tok0) !== -1) found = true;
          }
          wholeMask &= tokMask;
          if (!found) (missing = missing || []).push(t);
        }
        var worst = wholeMask ? KIND.EXACT : KIND.PARTIAL;
        if (!missing) { kinds[i] = worst; continue; }
        var viaSynonym = null;
        for (var a = 0; a < alts.length && !viaSynonym; a++) {
          if (alts[a].tokens.every(function (tok) { return directKind(e, tok, fields) >= 0; })) viaSynonym = alts[a];
        }
        if (viaSynonym) { kinds[i] = KIND.SYNONYM; reasons[i] = viaSynonym.reason; continue; }
        if (!broad || !nameFields.length) continue;
        var kind = worst, reason = null, ok = true;
        for (var m = 0; m < missing.length && ok; m++) {
          var tok = tokens[missing[m]], form = broadForms[missing[m]];
          if (form.stem && directKind(e, form.stem, nameFields) >= 0) {
            kind = Math.max(kind, KIND.SIMILAR);
            reason = reason || 'Mot proche : « ' + tok + ' » → « ' + form.stem + ' »';
            continue;
          }
          var near = form.fuzzy ? form.fuzzy(i, nameFields) : null;
          if (near) {
            kind = KIND.APPROX;
            reason = 'Approchée : « ' + tok + ' » ≈ « ' + near + ' »';
            continue;
          }
          ok = false;
        }
        if (ok) { kinds[i] = kind; reasons[i] = reason; }
      }
      alts.forEach(function (alt) { alt.added.forEach(function (w) { if (terms.indexOf(w) === -1) terms.push(w); }); });
      if (broad) {
        broadForms.forEach(function (form) {
          if (form.stem && terms.indexOf(form.stem) === -1) terms.push(form.stem);
          if (form.fuzzy) form.fuzzy.words.forEach(function (w) { if (terms.indexOf(w) === -1) terms.push(w); });
        });
      }
      matcher.kinds = kinds;
      matcher.reasons = reasons;
      matcher.terms = terms;
      matcher.broadSkipped = state.broad && !broad;
    }

    /** Mots des noms et descriptions (jamais des tickers), regroupés par longueur, avec leurs séries. */
    function vocabulary() {
      if (index.vocab) return index.vocab;
      var entries = textIndex();
      var tickerWords = Object.create(null), postings = Object.create(null), byLength = [];
      entries.forEach(function (e) { e.w[0].split(' ').forEach(function (w) { if (w) tickerWords[w] = true; }); });
      entries.forEach(function (e, i) {
        [1, 2].forEach(function (fi) {
          e.w[fi].split(' ').forEach(function (w) {
            // ni chiffres (« 10 ans » ≠ « 30 ans »), ni ticker cité dans un texte, ni mot trop court
            if (w.length < 3 || /\d/.test(w) || tickerWords[w]) return;
            var list = postings[w];
            if (!list) {
              list = postings[w] = [];
              (byLength[w.length] = byLength[w.length] || []).push(w);
            }
            var code = i * 3 + fi;
            if (list[list.length - 1] !== code) list.push(code);
          });
        });
      });
      index.vocab = { tickerWords: tickerWords, postings: postings, byLength: byLength };
      return index.vocab;
    }

    /**
     * Mots du catalogue proches de `tok` (fautes de frappe), ou null. Renvoie une fonction
     * (série, champs) → mot proche trouvé, avec la liste des mots proches dans `.words`.
     * Jamais pour un mot avec chiffre ni pour un ticker connu : un identifiant n'est pas « corrigé ».
     */
    function fuzzyLookup(tok) {
      var max = fuzzyBudget(tok);
      var vocab = vocabulary();
      if (!max || /\d/.test(tok) || vocab.tickerWords[tok]) return null;
      var near = [];
      for (var len = tok.length - max; len <= tok.length + max; len++) {
        (vocab.byLength[len] || []).forEach(function (w) {
          if (w !== tok && editDistance(tok, w, max) <= max) near.push(w);
        });
      }
      if (!near.length) return null;
      var hits = Object.create(null);
      near.forEach(function (w) {
        vocab.postings[w].forEach(function (code) {
          var i = (code / 3) | 0;
          (hits[i] = hits[i] || []).push([w, code % 3]);
        });
      });
      var lookup = function (i, fields) {
        var hs = hits[i];
        if (!hs) return null;
        for (var k = 0; k < hs.length; k++) { if (fields.indexOf(hs[k][1]) !== -1) return hs[k][0]; }
        return null;
      };
      lookup.words = near;
      return lookup;
    }

    /** Vue calculée : univers visibles (triés) + séries correspondantes, les plus sûres d'abord. */
    function computeView() {
      var active = anyActive() || navigationSet !== null;
      var rows = [];
      var totalSeries = 0;
      var kindCounts = {};
      var ranked = !!(state.matcher && state.matcher.mode === 'text');
      state.universes.forEach(function (u) {
        var all = index.byUniverse[u.universeId] || [];
        if (!all.length && u.catalogueStatus === 'ready' && !u.seriesCount) return;
        var matched = all.filter(seriesMatches);
        if (state.filters.universeId && u.universeId !== state.filters.universeId) return;
        if (active && !matched.length) return;
        if (!active && state.filters.hideEmpty && !all.length) return;
        var best = null;
        if (ranked) {
          matched.sort(function (a, b) { return matchKind(a) - matchKind(b) || index.pos[a.seriesId] - index.pos[b.seriesId]; });
          matched.forEach(function (s) { var k = matchKind(s); kindCounts[k] = (kindCounts[k] || 0) + 1; });
          best = matched.length ? matchKind(matched[0]) : null;
        }
        totalSeries += matched.length;
        rows.push({ universe: u, all: all, matched: matched, best: best });
      });
      sortRows(rows, ranked);
      return { rows: rows, totalSeries: totalSeries, active: active, kindCounts: ranked ? kindCounts : null };
    }

    function sortRows(rows, ranked) {
      var key = state.sort.key, dir = state.sort.dir === 'desc' ? -1 : 1;
      var type = SORTABLE[key].type;
      var order = C.UNIVERSE_IDS;
      rows.sort(function (a, b) {
        // recherche texte sans tri choisi : les univers qui contiennent les correspondances les plus sûres d'abord
        if (ranked && !state.sort.custom && a.best !== b.best) return a.best - b.best;
        var va = a.universe[key], vb = b.universe[key];
        if (key === 'seriesCount') { va = a.matched.length; vb = b.matched.length; }
        var na = va === null || va === undefined, nb = vb === null || vb === undefined;
        if (na !== nb) return na ? 1 : -1;     // valeurs absentes toujours en fin de liste
        var cmp = 0;
        if (!na) {
          if (type === 'number') cmp = va - vb;
          else if (type === 'status') cmp = STATUS_ORDER[statusKey(va)] - STATUS_ORDER[statusKey(vb)];
          else cmp = String(va).localeCompare(String(vb), 'fr');
        }
        if (cmp === 0) cmp = order.indexOf(a.universe.universeId) - order.indexOf(b.universe.universeId);
        return cmp * (cmp === 0 ? 1 : dir);
      });
    }

    function isExpanded(uid, active) {
      return active ? !state.collapsedActive[uid] : !!state.expanded[uid];
    }

    /* --- Squelette (créé une fois) ---------------------------------------------------- */

    function buildSkeleton() {
      dom.header = h('header', { className: 'dm-catalog-header' }, [
        h('div', { className: 'dm-catalog-header__brand' }, [
          h('span', { className: 'dm-catalog-header__logo logo-squares', 'aria-hidden': 'true' }, ['blue', 'teal', 'gold', 'red'].map(function (c) {
            return h('span', { className: 'logo-square ' + c });
          })),
          h('div', { className: 'dm-catalog-header__titles' }, [
            h('p', { className: 'dm-catalog-header__eyebrow' }, ['Trame', h('span', { className: 'dm-catalog-sep', 'aria-hidden': 'true', text: '/' }), 'Workspace']),
            h('h1', { className: 'dm-catalog-header__title', text: 'Choix des données' })
          ])
        ]),
        h('p', { className: 'dm-catalog-header__subtitle', text: 'Séries du DataLoader — sélectionnez une donnée pour l\'associer à un élément.' }),
        h('div', { className: 'dm-catalog-header__actions' }, [
          h('button', { type: 'button', className: 'dm-ui-btn dm-ui-btn--sm dm-catalog-header__back', 'data-dm-action': 'cancel' }, [icon('back'), state.closeLabel])
        ])
      ]);
      dom.context = h('div', { className: 'dm-catalog-context' });

      dom.stats = h('section', { className: 'dm-catalog-stats', 'aria-label': 'Synthèse du catalogue' });

      dom.search = h('input', {
        type: 'search', id: 'dm-catalog-search', className: 'dm-catalog-searchbar__input', autocomplete: 'off', spellcheck: 'false',
        placeholder: 'Rechercher un ticker, un nom ou une description…', 'aria-describedby': 'dm-catalog-search-hint dm-catalog-search-error',
        maxlength: String(C.LIMITS.regexMaxLength + 50), 'data-dm-role': 'search'
      });
      dom.clear = h('button', { type: 'button', className: 'dm-catalog-searchbar__clear', 'data-dm-action': 'clear-search', 'aria-label': 'Effacer la recherche', title: 'Effacer (Échap)', hidden: true }, icon('close'));
      dom.regex = h('input', { type: 'checkbox', role: 'switch', className: 'dm-catalog-regex__input', id: 'dm-catalog-regex', 'data-dm-role': 'regex' });
      dom.searchHint = h('p', { className: 'dm-catalog-search__hint', id: 'dm-catalog-search-hint' });
      dom.searchError = h('p', { className: 'dm-catalog-search__error', id: 'dm-catalog-search-error', role: 'alert', hidden: true });
      dom.searchStatus = h('p', { className: 'dm-catalog-search__status', role: 'status', 'aria-live': 'polite', 'data-dm-role': 'search-status', hidden: true });
      dom.scope = h('div', { className: 'dm-catalog-scope', role: 'group', 'aria-label': 'Champs inclus dans la recherche' },
        [h('span', { className: 'dm-catalog-scope__label', text: 'Rechercher dans' })].concat(FIELDS.map(function (f) {
          return h('button', { type: 'button', className: 'dm-catalog-chip', 'data-dm-action': 'toggle-field', 'data-field': f.key, 'aria-pressed': 'true', 'data-dm-focus-key': 'field-' + f.key }, f.label);
        })));
      dom.broad = h('input', { type: 'checkbox', className: 'dm-catalog-check__input', id: 'dm-catalog-broad', 'data-dm-role': 'broad' });
      dom.broad.checked = state.broad;
      // sous la barre (ligne d'aide) : sur la ligne de recherche, il écraserait le champ de saisie
      dom.searchMeta = h('div', { className: 'dm-catalog-search__meta' }, [dom.searchHint, h('label', { className: 'dm-catalog-broad', 'for': 'dm-catalog-broad',
        title: 'Inclure les mots proches (pluriel → singulier) et les fautes de frappe, sur le nom et la description seulement (jamais sur le ticker). Ces résultats sont signalés et classés après les autres.' },
        [dom.broad, 'Mots proches et fautes de frappe'])]);
      dom.filters = h('div', { className: 'dm-catalog-filters', role: 'group', 'aria-label': 'Filtres' });
      dom.activeFilters = h('div', { className: 'dm-catalog-active', 'aria-label': 'Filtres actifs', 'data-dm-role': 'active-filters', hidden: true });
      dom.resultbar = h('div', { className: 'dm-catalog-resultbar' });
      dom.navigation = h('div');
      dom.grouped = h('div');
      dom.basketDock = h('div', { className: 'dm-cs-dock', hidden: true });
      dom.displayMode = h('div');
      if (N && N.enabled(navigation)) dom.displayMode.innerHTML = N.switchHtml(navigation);

      var searchSection = h('section', { className: 'dm-catalog-search', role: 'search', 'aria-label': 'Recherche dans le catalogue' }, [
        h('div', { className: 'dm-catalog-search__row' }, [
          h('div', { className: 'dm-catalog-searchbar' }, [
            h('label', { className: 'dm-ui-sr-only', 'for': 'dm-catalog-search', text: 'Rechercher une série' }),
            icon('search', 'dm-catalog-searchbar__icon'),
            dom.search,
            h('kbd', { className: 'dm-catalog-kbd', title: 'Raccourci : touche /', 'aria-hidden': 'true', text: '/' }),
            dom.clear,
            h('span', { className: 'dm-catalog-searchbar__divider', 'aria-hidden': 'true' }),
            h('label', { className: 'dm-catalog-regex', 'for': 'dm-catalog-regex', title: 'Interpréter la saisie comme une expression régulière JavaScript' }, [
              dom.regex,
              h('span', { className: 'dm-catalog-regex__track', 'aria-hidden': 'true' }),
              h('span', { className: 'dm-catalog-regex__glyph', 'aria-hidden': 'true', text: '.*' }),
              'Regex'
            ])
          ]),
          dom.displayMode,
          dom.scope
        ]),
        dom.searchMeta,
        dom.searchStatus,
        dom.searchError,
        dom.filters,
        dom.activeFilters
      ]);

      dom.thead = h('thead', { className: 'dm-catalog-table__head' });
      dom.tbody = h('tbody');
      dom.table = h('table', { className: 'dm-catalog-table', 'aria-label': 'Univers de données' }, [
        h('caption', { className: 'dm-ui-sr-only', text: 'Univers de données du DataLoader' }),
        h('colgroup', {}, [
          h('col', { className: 'dm-catalog-col--name' }), h('col', { className: 'dm-catalog-col--desc' }),
          h('col', { className: 'dm-catalog-col--count' }), h('col', { className: 'dm-catalog-col--date' }),
          h('col', { className: 'dm-catalog-col--cov' }), h('col', { className: 'dm-catalog-col--cov' }),
          h('col', { className: 'dm-catalog-col--status' }), h('col', { className: 'dm-catalog-col--action' })
        ]),
        dom.thead, dom.tbody
      ]);
      dom.tableWrap = h('div', { className: 'dm-catalog-tablewrap dm-ui-scroll', tabindex: '-1' }, dom.table);
      dom.empty = h('div', { className: 'dm-catalog-empty', hidden: true });

      dom.preview = h('aside', { className: 'dm-catalog-preview', 'aria-label': 'Aperçu de la série sélectionnée' });
      dom.toast = h('div', { className: 'dm-catalog-toast', role: 'status', 'aria-live': 'polite', hidden: true });

      dom.results = h('section', { className: 'dm-catalog-results', 'aria-label': 'Résultats' }, [dom.navigation, dom.grouped, dom.resultbar, dom.tableWrap, dom.empty]);
      var main = h('main', { className: 'dm-catalog-main' }, [
        dom.stats,
        searchSection,
        dom.results,
        h('p', { className: 'dm-catalog-footnote' }, [
          icon('info', 'dm-catalog-icon--xs'),
          'Une série est un couple ticker · champ d\'un univers du DataLoader. Les fréquences sont estimées à partir des données. Début et fin : première et dernière valeur du ticker pour ce champ.'
        ])
      ]);
      append(rootElement, [state.chrome === 'none' ? null : dom.header, dom.context, h('div', { className: 'dm-catalog-layout' }, [main, dom.preview]), dom.toast, dom.basketDock]);
    }

    /* --- Rendu ------------------------------------------------------------------------- */

    function renderAll() {
      renderContext();
      renderStats();
      renderSearchMeta();
      renderFilters();
      renderTable();
      renderPreview();
    }

    function currentSeries() {
      return state.context && state.context.currentSeriesId ? index.seriesById[state.context.currentSeriesId] || null : null;
    }

    function renderContext() {
      var ctx = state.context;
      dom.context.textContent = '';
      dom.context.className = 'dm-catalog-context' + (ctx ? ' dm-catalog-context--binding' : ' dm-catalog-context--free');
      if (!ctx) {
        append(dom.context, [
          icon('info', 'dm-catalog-icon--sm'),
          h('p', { className: 'dm-catalog-context__text' }, [
            h('strong', { text: 'Consultation libre' }),
            ' : pour relier une série, ouvrez une présentation et double-cliquez sur un graphe ou un tableau.'
          ])
        ]);
        return;
      }
      var cur = currentSeries();
      var curNode;
      if (!ctx.currentSeriesId) {
        curNode = h('span', { className: 'dm-catalog-context__current dm-catalog-context__current--none', text: 'Aucune série reliée actuellement' });
      } else if (!cur) {
        curNode = h('span', { className: 'dm-catalog-context__current dm-catalog-context__current--lost' }, [
          icon('warning', 'dm-catalog-icon--xs'), 'Série actuelle introuvable dans le catalogue : ', h('code', { text: ctx.currentSeriesId })
        ]);
      } else {
        curNode = h('span', { className: 'dm-catalog-context__current' }, [
          h('span', { className: 'dm-catalog-context__label', text: 'Série actuelle' }),
          h('span', { className: 'dm-catalog-ticker dm-catalog-ticker--sm', text: cur.ticker }),
          h('span', { className: 'dm-catalog-context__series', text: cur.label })
        ]);
        curNode = [curNode, h('button', {
          type: 'button', className: 'dm-catalog-linkbtn dm-catalog-context__show', 'data-dm-action': 'show-current',
          title: 'Déplier son univers et la montrer dans la liste (rien n\'est sélectionné ni modifié)'
        }, 'Voir la série actuelle')];
      }
      append(dom.context, [
        h('span', { className: 'dm-catalog-context__icon' }, icon('swap')),
        h('div', { className: 'dm-catalog-context__body' }, [
          h('p', { className: 'dm-catalog-context__title', text: 'Remplacement d\'une donnée' }),
          h('p', { className: 'dm-catalog-context__ids' }, [
            'Liaison ', h('code', { text: ctx.bindingId }),
            h('span', { className: 'dm-catalog-sep', 'aria-hidden': 'true', text: '·' }), 'élément ', h('code', { text: ctx.elementId }),
            h('span', { className: 'dm-catalog-sep', 'aria-hidden': 'true', text: '·' }), 'slide ', h('code', { text: ctx.slideId })
          ])
        ])
      ].concat(curNode, [
        h('button', { type: 'button', className: 'dm-ui-btn dm-ui-btn--sm dm-catalog-context__cancel', 'data-dm-action': 'cancel' }, 'Annuler le remplacement')
      ]));
    }

    function renderStats() {
      dom.stats.textContent = '';
      var us = state.universes;
      var counts = { up_to_date: 0, stale: 0, error: 0, unknown: 0 };
      var latest = null;
      var minStart = null, maxEnd = null;
      us.forEach(function (u) {
        counts[statusKey(u.updateStatus)] += 1;
        if (u.lastUpdateAt && (!latest || u.lastUpdateAt > latest.lastUpdateAt)) latest = u;
        if (u.coverageStart && (!minStart || u.coverageStart < minStart)) minStart = u.coverageStart;
        if (u.coverageEnd && (!maxEnd || u.coverageEnd > maxEnd)) maxEnd = u.coverageEnd;
      });
      var bar = h('div', { className: 'dm-catalog-statusbar', role: 'img', 'aria-label': C.DATA_STATUSES.map(function (k) { return counts[k] + ' ' + U.formatDataStatus(k); }).join(', ') });
      C.DATA_STATUSES.forEach(function (k) {
        if (counts[k]) bar.appendChild(h('span', { className: 'dm-catalog-statusbar__seg dm-catalog-statusbar__seg--' + k, style: 'flex-grow:' + counts[k] }));
      });
      append(dom.stats, [
        statCard('layers', 'Univers', String(us.length), 'Univers déclarés dans le DataLoader', false),
        statCard('database', 'Séries disponibles', String(state.series.length), 'Couples ticker · champ avec des valeurs', false),
        statCard('clock', 'Dernière mise à jour', latest ? U.formatDate(latest.lastUpdateAt) : M.missingValue,
          latest ? 'Univers ' + latest.universeId + ' : dernière mise à jour' : 'Aucune date connue', false, true),
        h('div', { className: 'dm-catalog-stat dm-catalog-stat--status', title: 'Statut de mise à jour des univers dans le DataLoader' }, [
          h('p', { className: 'dm-catalog-stat__label' }, [icon('pulse', 'dm-catalog-icon--sm'), 'État des univers']),
          bar,
          h('p', { className: 'dm-catalog-stat__legend' }, C.DATA_STATUSES.map(function (k) {
            return h('span', { className: 'dm-catalog-legend dm-catalog-legend--' + k }, [h('span', { className: 'dm-catalog-legend__dot', 'aria-hidden': 'true' }), counts[k] + ' ' + STATUS_COUNT_LABELS[k][counts[k] > 1 ? 1 : 0]]);
          }))
        ]),
        statCard('calendar', 'Couverture', minStart || maxEnd ? U.formatDate(minStart) + ' → ' + U.formatDate(maxEnd) : M.missingValue, 'Du premier début à la dernière fin', false, true)
      ]);
    }

    function statCard(iconName, label, value, hint, demo, small) {
      return h('div', { className: 'dm-catalog-stat' }, [
        h('p', { className: 'dm-catalog-stat__label' }, [icon(iconName, 'dm-catalog-icon--sm'), label]),
        h('p', { className: 'dm-catalog-stat__value' + (small ? ' dm-catalog-stat__value--sm' : ''), title: value, text: value }),
        h('p', { className: 'dm-catalog-stat__hint', title: hint }, [
          demo ? h('span', { className: 'dm-ui-badge dm-ui-badge--demo dm-catalog-stat__demo', title: M.demoData, text: M.demoBadge }) : null, hint
        ])
      ]);
    }

    function renderSearchMeta() {
      dom.clear.hidden = !state.query;
      dom.regex.checked = state.regex;
      dom.search.classList.toggle('dm-catalog-searchbar__input--regex', state.regex);
      dom.search.placeholder = state.regex ? 'Expression régulière, ex. ^(SAP|SIE) GY' : 'Rechercher un ticker, un nom ou une description…';
      dom.searchHint.textContent = state.regex
        ? 'Mode regex : syntaxe JavaScript, insensible à la casse, ' + C.LIMITS.regexMaxLength + ' caractères maximum ; quantificateurs imbriqués refusés' +
          (state.workerUnavailable ? ' (protection contre les expressions coûteuses limitée sur ce navigateur).' : ' ; évaluation interrompue au-delà de ' + (state.regexBudgetMs / 1000).toLocaleString('fr-FR') + ' s.')
        : 'Recherche simple, insensible à la casse et aux accents. Plusieurs mots : tous doivent être présents. Classement : exactes, partielles, ' +
          (state.synonyms.groups.length ? 'synonymes validés (' + plural(state.synonyms.groups.length, 'groupe', 'groupes') + '), ' : 'synonymes (aucun configuré), ') +
          (state.broad ? 'mots proches puis approchées.' : 'sans mots proches ni approximations.') + ' Raccourci : « / ».';
      dom.broad.disabled = state.regex;
      dom.broad.checked = state.broad;
      if (state.searchError) {
        dom.searchError.hidden = false;
        dom.searchError.textContent = '';
        append(dom.searchError, [icon('warning', 'dm-catalog-icon--xs'), state.searchError.message + ' La recherche n\'est pas appliquée.']);
        dom.search.setAttribute('aria-invalid', 'true');
      } else {
        dom.searchError.hidden = true;
        dom.searchError.textContent = '';
        dom.search.removeAttribute('aria-invalid');
      }
      Array.prototype.forEach.call(dom.scope.querySelectorAll('[data-field]'), function (b) {
        b.setAttribute('aria-pressed', state.fields[b.getAttribute('data-field')] ? 'true' : 'false');
      });
    }

    /** Valeurs présentes dans le catalogue, par filtre (calculées une fois : la liste des options reste stable). */
    function facetValues() {
      if (index.facetValues) return index.facetValues;
      var seen = {};
      SELECT_FILTERS.forEach(function (d) { seen[d.key] = {}; });
      state.series.forEach(function (s) { SELECT_FILTERS.forEach(function (d) { valuesOf(d, s).forEach(function (v) { seen[d.key][v] = true; }); }); });
      var ordered = function (key, order) {
        var keys = Object.keys(seen[key]);
        var known = order ? order.filter(function (k) { return seen[key][k]; }) : keys.filter(function (k) { return k !== NONE; }).sort();
        var other = order ? keys.filter(function (k) { return k !== NONE && order.indexOf(k) === -1; }).sort() : [];
        return known.concat(other).concat(seen[key][NONE] ? [NONE] : []);
      };
      index.facetValues = {
        universeId: state.universes.map(function (u) { return u.universeId; }),
        field: ordered('field'),
        frequency: ordered('frequency', FREQ_ORDER),
        observation: ordered('observation', FREQ_ORDER),
        unit: ordered('unit', C.UNITS),
        label: ordered('label')
      };
      return index.facetValues;
    }

    /**
     * Comptes à facettes : pour chaque filtre, nombre de séries par valeur compte tenu de la
     * recherche appliquée et de tous les AUTRES filtres (ce que donnerait le choix de cette valeur).
     */
    function facetCounts() {
      var f = state.filters;
      var counts = { statuses: {} };
      SELECT_FILTERS.forEach(function (d) { counts[d.key] = {}; });
      var bump = function (key, v) { counts[key][v] = (counts[key][v] || 0) + 1; };
      state.series.forEach(function (s) {
        if (!searchMatches(s)) return;
        var vals = SELECT_FILTERS.map(function (d) { return valuesOf(d, s); });
        var st = statusValue(s);
        var failed = null, fails = 0;
        SELECT_FILTERS.forEach(function (d, i) { if (f[d.key] && vals[i].indexOf(f[d.key]) === -1) { fails += 1; failed = d.key; } });
        if (f.statuses.length && f.statuses.indexOf(st) === -1) { fails += 1; failed = 'statuses'; }
        if (fails > 1) return;
        SELECT_FILTERS.forEach(function (d, i) { if (!fails || failed === d.key) vals[i].forEach(function (v) { bump(d.key, v); }); });
        if (!fails || failed === 'statuses') bump('statuses', st);
      });
      return counts;
    }

    function renderFilters() {
      var focusKey = focusedKey();
      var f = state.filters;
      var values = facetValues();
      var counts = facetCounts();
      dom.filters.textContent = '';
      var selects = SELECT_FILTERS.map(function (d) {
        var opts = values[d.key];
        // une liste sans aucune valeur renseignée n'apporte rien (ex. unité, absente du DataLoader)
        if (!f[d.key] && (!opts.length || (d.key !== 'universeId' && opts.every(function (k) { return k === NONE; })))) return null;
        var select = h('select', {
          className: 'dm-ui-select dm-catalog-filter__select', 'data-dm-filter': d.key, 'data-dm-focus-key': 'filter-' + d.key,
          'aria-label': 'Filtrer par ' + d.label.toLowerCase(), title: d.label
        }, [h('option', { value: '', text: d.all })].concat(opts.map(function (k) {
          var n = counts[d.key][k] || 0;
          return h('option', { value: k, text: d.text(k) + ' (' + n + ')', disabled: n === 0 && f[d.key] !== k && d.key !== 'universeId' ? true : null });
        })));
        select.value = f[d.key];
        return select;
      });

      var statusGroup = h('div', { className: 'dm-catalog-filter__chips', role: 'group', 'aria-label': 'Filtrer par statut de mise à jour de l\'univers' },
        C.DATA_STATUSES.map(function (k) {
          var n = counts.statuses[k] || 0;
          return h('button', {
            type: 'button', className: 'dm-catalog-chip dm-catalog-chip--status dm-catalog-chip--' + k, 'data-dm-action': 'toggle-status', 'data-status': k,
            'aria-pressed': f.statuses.indexOf(k) !== -1 ? 'true' : 'false', 'data-dm-focus-key': 'status-' + k,
            title: 'Statut de mise à jour de l\'univers de la série (le DataLoader ne fournit pas de statut par série)'
          }, [h('span', { className: 'dm-catalog-legend__dot', 'aria-hidden': 'true' }), U.formatDataStatus(k), h('span', { className: 'dm-catalog-chip__count', text: String(n) })]);
        }));
      var hide = h('input', { type: 'checkbox', className: 'dm-catalog-check__input', 'data-dm-filter': 'hideEmpty', id: 'dm-catalog-hide-empty', 'data-dm-focus-key': 'filter-hideEmpty' });
      hide.checked = f.hideEmpty;
      append(dom.filters, [
        h('span', { className: 'dm-catalog-filters__label' }, [icon('filter', 'dm-catalog-icon--sm'), 'Filtres'])
      ].concat(selects, [
        statusGroup,
        h('label', { className: 'dm-catalog-check', 'for': 'dm-catalog-hide-empty', hidden: N && N.enabled(navigation), title: 'Hors recherche : masque les univers sans série' }, [hide, 'Masquer les univers vides'])
      ]));
      renderActiveFilters();
      restoreFocus(focusKey);
    }

    /** Résumé des filtres actifs : chacun est visible et retirable individuellement. */
    function renderActiveFilters() {
      var f = state.filters;
      dom.activeFilters.textContent = '';
      var chips = SELECT_FILTERS.filter(function (d) { return f[d.key]; }).map(function (d) {
        return activeChip(d.key, d.label, d.text(f[d.key]));
      });
      if (f.statuses.length) {
        chips.push(activeChip('statuses', 'Statut de l\'univers', f.statuses.map(function (k) { return U.formatDataStatus(k); }).join(' ou ')));
      }
      dom.activeFilters.hidden = !chips.length;
      if (!chips.length) return;
      append(dom.activeFilters, [
        h('span', { className: 'dm-catalog-active__label', text: chips.length > 1 ? chips.length + ' filtres cumulés :' : 'Filtre actif :' })
      ].concat(chips, [
        h('button', { type: 'button', className: 'dm-catalog-linkbtn', 'data-dm-action': 'reset-filters', 'data-dm-focus-key': 'reset-filters' }, 'Réinitialiser')
      ]));
    }

    function activeChip(key, label, value) {
      return h('span', { className: 'dm-catalog-active__chip', 'data-dm-active-filter': key }, [
        h('span', { className: 'dm-catalog-active__k', text: label + ' : ' }), h('strong', { text: value }),
        h('button', { type: 'button', className: 'dm-catalog-active__remove', 'data-dm-action': 'clear-filter', 'data-filter': key,
          'data-dm-focus-key': 'clear-filter-' + key, 'aria-label': 'Retirer le filtre ' + label, title: 'Retirer ce filtre' }, icon('close'))
      ]);
    }

    function renderTable() {
      navigation.query = state.query; navigation.applied = state.appliedQuery;
      navigationSet = null;
      if (renderGroupedCatalogue()) return;
      dom.resultbar.hidden = false;
      if (N && N.enabled(navigation)) {
        dom.displayMode.innerHTML = N.switchHtml(navigation);
        dom.navigation.innerHTML = N.html(navigation, !!opts.reload);
        if (!state.appliedQuery.trim() && N.mode(navigation) === 'categories') {
          var selected = N.filter(navigation, state.series);
          if (selected === null) {
            dom.resultbar.hidden = dom.tableWrap.hidden = dom.empty.hidden = true;
            return;
          }
          navigationSet = new Set(selected.map(function (s) { return s.seriesId; }));
        }
      }
      var focusKey = focusedKey();
      var view = computeView();
      // Compteur de résultats
      dom.resultbar.textContent = '';
      var label = state.searchError
        ? [h('strong', { text: 'Recherche non appliquée' }), ' — aucun résultat n\'a été calculé pour cette saisie.']
        : view.active
        ? [h('strong', { text: String(view.totalSeries) }), ' ' + (view.totalSeries > 1 ? 'séries correspondantes' : 'série correspondante') + ' dans ', h('strong', { text: String(view.rows.length) }), ' ' + (view.rows.length > 1 ? 'univers' : 'univers')]
        : [h('strong', { text: String(view.rows.length) }), ' univers', h('span', { className: 'dm-catalog-sep', 'aria-hidden': 'true', text: '·' }), h('strong', { text: String(view.totalSeries) }), ' séries'];
      append(dom.resultbar, [
        h('p', { className: 'dm-catalog-resultbar__count', 'aria-live': 'polite', 'data-dm-role': 'result-count' }, label.concat([
          h('span', { className: 'dm-catalog-resultbar__total', text: ' — sur ' + plural(state.series.length, 'série', 'séries') + ' du DataLoader' }),
          filtersActive() && !state.searchError ? h('span', { className: 'dm-catalog-resultbar__filters', 'data-dm-role': 'filters-note', text: ' · ' + plural(activeFilterCount(), 'filtre actif', 'filtres actifs') }) : null,
          kindSummary(view)
        ])),
        h('div', { className: 'dm-catalog-resultbar__actions' }, [
          h('button', { type: 'button', className: 'dm-catalog-linkbtn', 'data-dm-action': 'expand-all', disabled: !view.rows.length ? true : null }, 'Tout déplier'),
          h('button', { type: 'button', className: 'dm-catalog-linkbtn', 'data-dm-action': 'collapse-all', disabled: !view.rows.length ? true : null }, 'Tout replier')
        ])
      ]);

      renderHead();
      dom.tbody.textContent = '';
      if (!state.universes.length) {
        showEmpty('database', 'Catalogue vide', 'Le DataLoader n\'a renvoyé aucun univers.', false);
        return;
      }
      if (state.searchError) {
        // Une erreur n'est jamais présentée comme une liste (vide ou complète) de résultats.
        showEmpty('warning', 'Recherche non appliquée', state.searchError.message, true, 'error');
        return;
      }
      if (!view.rows.length) {
        showEmpty('search', 'Aucun résultat',
          'Aucune série ne correspond' + (state.appliedQuery.trim() ? ' à « ' + state.appliedQuery + ' »' : '') + (filtersActive() ? ' avec les filtres actifs' : '') + '.', true);
        return;
      }
      dom.empty.hidden = true;
      dom.tableWrap.hidden = false;
      view.rows.forEach(function (row) {
        var u = row.universe;
        var expanded = isExpanded(u.universeId, view.active);
        var detailId = 'dm-catalog-detail-' + u.universeId;
        var countCell = view.active
          ? h('span', { className: 'dm-catalog-count', title: row.matched.length + ' séries correspondantes sur ' + row.all.length }, [h('strong', { text: String(row.matched.length) }), h('span', { className: 'dm-catalog-count__of', text: ' / ' + row.all.length })])
          : h('span', { className: 'dm-catalog-count' }, h('strong', { text: String(row.all.length) }));
        var tr = h('tr', {
          className: 'dm-catalog-urow' + (expanded ? ' dm-catalog-urow--expanded' : '') + (row.all.length ? '' : ' dm-catalog-urow--empty'),
          'data-dm-universe-id': u.universeId, 'data-dm-action': 'toggle-universe', tabindex: '-1', 'data-dm-focus-key': 'urow-' + u.universeId
        }, [
          h('th', { scope: 'row', className: 'dm-catalog-urow__name' }, [
            h('span', { className: 'dm-catalog-uname', title: u.universeId, text: u.label || u.universeId })
          ]),
          h('td', { className: 'dm-catalog-urow__desc' }, u.description
            ? h('span', { text: u.description })
            : h('span', { className: 'dm-catalog-missing', text: M.missingValue })),
          h('td', { className: 'dm-catalog-num' }, countCell),
          h('td', { className: 'dm-catalog-num' }, missingAware(U.formatDate(u.lastUpdateAt), !u.lastUpdateAt)),
          h('td', { className: 'dm-catalog-num' }, missingAware(U.formatDate(u.coverageStart), !u.coverageStart)),
          h('td', { className: 'dm-catalog-num' }, missingAware(U.formatDate(u.coverageEnd), !u.coverageEnd)),
          h('td', {}, statusBadge(u.updateStatus)),
          h('td', { className: 'dm-catalog-urow__action' }, h('button', {
            type: 'button', className: 'dm-catalog-expand', 'data-dm-action': 'toggle-universe', 'data-dm-universe-id': u.universeId,
            'aria-expanded': expanded ? 'true' : 'false', 'aria-controls': detailId, 'data-dm-focus-key': 'expand-' + u.universeId,
            'aria-label': (expanded ? 'Replier' : 'Déplier') + ' l\'univers ' + u.universeId
          }, [h('span', { className: 'dm-catalog-expand__text', text: expanded ? 'Masquer' : 'Séries' }), icon('chevron', 'dm-catalog-expand__chevron')]))
        ]);
        dom.tbody.appendChild(tr);
        if (expanded) {
          dom.tbody.appendChild(h('tr', { className: 'dm-catalog-detailrow', id: detailId }, h('td', { colspan: '8' }, seriesTable(u, row, view.active))));
        }
      });
      applyRoving();
      restoreFocus(focusKey);
    }

    /** Répartition des résultats par type de correspondance : rien n'est mélangé sans être dit. */
    function kindSummary(view) {
      if (!view.kindCounts || state.searchError) return null;
      var c = view.kindCounts;
      var parts = [];
      var exact = (c[KIND.TICKER] || 0) + (c[KIND.EXACT] || 0);
      if (exact) parts.push(plural(exact, 'exacte', 'exactes'));
      if (c[KIND.PARTIAL]) parts.push(plural(c[KIND.PARTIAL], 'partielle', 'partielles'));
      if (c[KIND.SYNONYM]) parts.push(c[KIND.SYNONYM] + ' par synonyme');
      if (c[KIND.SIMILAR]) parts.push(c[KIND.SIMILAR] + ' par mot proche');
      if (c[KIND.APPROX]) parts.push(plural(c[KIND.APPROX], 'approchée', 'approchées'));
      var extra = state.matcher.broadSkipped ? ' (plus de ' + MAX_BROAD_TOKENS + ' mots : ni mots proches ni approximations)' : '';
      return parts.length ? h('span', { className: 'dm-catalog-resultbar__kinds', 'data-dm-role': 'kind-summary', text: ' — ' + parts.join(', ') + extra }) : null;
    }

    function showEmpty(iconName, title, text, withReset, tone) {
      dom.tableWrap.hidden = true;
      dom.empty.hidden = false;
      dom.empty.textContent = '';
      dom.empty.className = 'dm-catalog-empty' + (tone ? ' dm-catalog-empty--' + tone : '');
      dom.empty.setAttribute('data-dm-state', tone || 'empty');
      append(dom.empty, [
        h('span', { className: 'dm-catalog-empty__icon' }, icon(iconName)),
        h('p', { className: 'dm-catalog-empty__title', text: title }),
        h('p', { className: 'dm-catalog-empty__text', text: text }),
        withReset ? h('div', { className: 'dm-catalog-empty__actions' }, [
          state.query ? h('button', { type: 'button', className: 'dm-ui-btn dm-ui-btn--sm', 'data-dm-action': 'clear-search' }, 'Effacer la recherche') : null,
          filtersActive() ? h('button', { type: 'button', className: 'dm-ui-btn dm-ui-btn--sm', 'data-dm-action': 'reset-filters' }, 'Réinitialiser les filtres') : null
        ]) : null
      ]);
    }

    function renderHead() {
      dom.thead.textContent = '';
      var th = function (key, label, cls) {
        if (!key) return h('th', { scope: 'col', className: cls || null }, label);
        var active = state.sort.key === key;
        return h('th', { scope: 'col', className: cls || null, 'aria-sort': active ? (state.sort.dir === 'asc' ? 'ascending' : 'descending') : 'none' },
          h('button', { type: 'button', className: 'dm-catalog-sort' + (active ? ' dm-catalog-sort--active' : ''), 'data-dm-action': 'sort', 'data-sort': key, 'data-dm-focus-key': 'sort-' + key, title: 'Trier par ' + label },
            [label, icon(active ? (state.sort.dir === 'asc' ? 'sortAsc' : 'sortDesc') : 'sort', 'dm-catalog-sort__icon')]));
      };
      append(dom.thead, h('tr', {}, [
        th('universeId', 'Univers'), th(null, 'Description'), th('seriesCount', 'Séries', 'dm-catalog-num'),
        th('lastUpdateAt', 'Dernière MAJ', 'dm-catalog-num'), th('coverageStart', 'Début', 'dm-catalog-num'),
        th('coverageEnd', 'Fin', 'dm-catalog-num'), th('updateStatus', 'Statut'),
        h('th', { scope: 'col', className: 'dm-catalog-urow__action' }, h('span', { className: 'dm-ui-sr-only', text: 'Dépliage' }))
      ]));
    }

    /** Badge du type de correspondance (aucun pour une correspondance partielle ordinaire). */
    function kindBadge(s) {
      var k = matchKind(s);
      var b = k === null ? null : KIND_BADGES[k];
      if (!b) return null;
      var reason = state.matcher.reasons[index.pos[s.seriesId]];
      return h('span', { className: 'dm-catalog-kind dm-catalog-kind--' + b.tone, 'data-dm-kind': b.tone, title: reason || b.title, text: b.text });
    }

    function seriesTable(u, row, active) {
      if (!row.all.length) {
        return h('div', { className: 'dm-catalog-series dm-catalog-series--empty' }, [
          icon('info', 'dm-catalog-icon--sm'),
          h('p', { text: u.description || ('Aucune série enregistrée pour l\'univers ' + u.universeId + '.') })
        ]);
      }
      var list = active ? row.matched : row.all;
      var cur = state.context ? state.context.currentSeriesId : null;
      var rangesFor = function (s, field, text) {
        var t = text === undefined ? String(s[field] || '') : text;
        return state.matcher && state.fields[field] ? state.matcher.ranges(t) : [];
      };
      var tbody = h('tbody');
      var limit = state.rowLimits[u.universeId] || MAX_ROWS;   // « Afficher 300 de plus » l'augmente
      var hidden = Math.max(0, list.length - limit);
      if (hidden && state.selectedSeriesId && !list.slice(0, limit).some(function (s) { return s.seriesId === state.selectedSeriesId; })) {
        var sel = index.seriesById[state.selectedSeriesId];
        if (sel && sel.universeId === u.universeId) list = [sel].concat(list);   // la série choisie reste visible
      }
      list.slice(0, limit).forEach(function (s) {
        var md = s.metadata || {};
        var selected = s.seriesId === state.selectedSeriesId;
        var isCurrent = s.seriesId === cur;
        var name = displayName(s);
        tbody.appendChild(h('tr', {
          className: 'dm-catalog-srow' + (selected ? ' dm-catalog-srow--selected' : '') + (isCurrent ? ' dm-catalog-srow--current' : ''),
          'data-dm-series-id': s.seriesId, 'data-dm-universe-id': s.universeId, 'data-dm-action': 'select-series',
          'aria-selected': selected ? 'true' : 'false', tabindex: '-1', 'data-dm-focus-key': 'row-' + s.seriesId
        }, [
          h('td', { className: 'dm-catalog-srow__ticker' }, [
            // un seul enfant dans la pastille (inline-flex) : le texte surligné reste d'un tenant, espaces compris
            h('span', { className: 'dm-catalog-ticker' }, h('span', {}, highlighted(s.ticker, rangesFor(s, 'ticker')))),
            isCurrent ? h('span', { className: 'dm-ui-badge dm-ui-badge--info dm-catalog-current', text: 'Actuelle' }) : null,
            kindBadge(s)
          ]),
          h('td', { className: 'dm-catalog-srow__label' }, [
            // le champ en étiquette : les séries d'un même ticker se distinguent d'un coup d'œil
            h('span', { className: 'dm-catalog-srow__line' }, [
              s.field ? h('span', { className: 'dm-catalog-field', title: 'Champ du DataLoader' }, h('span', {}, highlighted(s.field, rangesFor(s, 'label', s.field)))) : null,
              h('span', { className: 'dm-catalog-srow__name' }, highlighted(name, rangesFor(s, 'label', name)))
            ]),
            s.description ? descNode(s.description, rangesFor(s, 'description')) : null
          ]),
          h('td', {}, missingAware(U.formatFrequency(md.updateFrequency), !md.updateFrequency)),
          h('td', { className: 'dm-catalog-num' }, missingAware(U.formatDate(md.coverageStart || null), !md.coverageStart)),
          h('td', { className: 'dm-catalog-num' }, missingAware(U.formatDate(md.coverageEnd || null), !md.coverageEnd)),
          h('td', {}, missingAware(unitLabel(md), !md.unit)),
          h('td', {}, statusBadge(md.dataStatus)),
          h('td', { className: 'dm-catalog-srow__action' }, h('button', {
            type: 'button', className: 'dm-ui-btn dm-ui-btn--sm dm-catalog-select' + (selected ? ' dm-catalog-select--on' : ''),
            'data-dm-action': 'select-series', 'data-dm-series-id': s.seriesId, 'aria-pressed': selected ? 'true' : 'false',
            'data-dm-focus-key': 'select-' + s.seriesId, 'aria-label': 'Sélectionner la série ' + s.ticker
          }, selected ? [icon('check', 'dm-catalog-icon--xs'), 'Sélectionnée'] : 'Sélectionner'))
        ]));
      });
      return h('div', { className: 'dm-catalog-series' }, h('table', { className: 'dm-catalog-stable', 'aria-label': 'Séries de l\'univers ' + u.universeId }, [
        h('thead', {}, h('tr', {}, ['Ticker', 'Série', 'Fréquence MAJ', 'Début', 'Fin', 'Unité · devise', 'Statut', ''].map(function (t, i) {
          return h('th', { scope: 'col', className: (i === 3 || i === 4) ? 'dm-catalog-num' : null }, t ? t : h('span', { className: 'dm-ui-sr-only', text: 'Action' }));
        }))),
        tbody,
        hidden ? h('tfoot', {}, h('tr', {}, h('td', { colspan: '8', className: 'dm-catalog-more' }, [
          h('span', { className: 'dm-catalog-missing', text: plural(hidden, 'autre série', 'autres séries') + ' dans cet univers.' }),
          h('button', {
            type: 'button', className: 'dm-catalog-linkbtn', 'data-dm-action': 'show-more', 'data-dm-universe-id': u.universeId,
            'data-dm-focus-key': 'more-' + u.universeId
          }, 'Afficher ' + Math.min(MAX_ROWS, hidden) + ' de plus'),
          h('span', { className: 'dm-catalog-missing', text: 'ou affinez la recherche (ticker, nom ou champ).' })
        ]))) : null
      ]));
    }

    /** Description d'une série ; marquée quand la recherche y a trouvé la correspondance (affichée alors dans le panneau). */
    function descNode(text, ranges) {
      return h('span', { className: 'dm-catalog-srow__desc' + (ranges.length ? ' dm-catalog-srow__desc--match' : '') }, highlighted(text, ranges));
    }

    /** Nom affiché à côté de l'étiquette de champ : le libellé sans son suffixe « · CHAMP ». */
    function displayName(s) {
      var label = String(s.label || '');
      var suffix = s.field ? ' · ' + s.field : '';
      return suffix && label.length > suffix.length && label.slice(-suffix.length) === suffix ? label.slice(0, -suffix.length) : label;
    }

    /* --- Navigation au clavier dans la liste (univers et séries) ------------------------ */

    function navItems() {
      return Array.prototype.slice.call(dom.tbody.querySelectorAll('tr.dm-catalog-urow, tr.dm-catalog-srow'));
    }

    /** Une seule ligne de la liste dans l'ordre de tabulation (la dernière visitée, sinon la première). */
    function applyRoving() {
      var items = navItems();
      if (!items.length) return;
      var target = items.filter(function (it) { return it.getAttribute('data-dm-focus-key') === state.navKey; })[0] || items[0];
      items.forEach(function (it) { it.tabIndex = it === target ? 0 : -1; });
    }

    function focusItem(item) {
      state.navKey = item.getAttribute('data-dm-focus-key');
      applyRoving();
      item.focus();
    }

    /** ↑ ↓ Début Fin : ligne voisine ; Entrée / Espace : déplier l'univers ou SÉLECTIONNER la série (jamais confirmer). */
    function handleListKeydown(ev, item) {
      var items = navItems();
      var i = items.indexOf(item);
      var next = ev.key === 'ArrowDown' ? items[i + 1] : ev.key === 'ArrowUp' ? items[i - 1]
        : ev.key === 'Home' ? items[0] : ev.key === 'End' ? items[items.length - 1] : null;
      if (next) { ev.preventDefault(); focusItem(next); return; }
      if (ev.key !== 'Enter' && ev.key !== ' ') return;
      ev.preventDefault();
      state.navKey = item.getAttribute('data-dm-focus-key');
      if (item.classList.contains('dm-catalog-urow')) toggleUniverse(item.getAttribute('data-dm-universe-id'));
      else selectSeries(item.getAttribute('data-dm-series-id'));
    }

    /** « Voir la série actuelle » : déplie son univers et la montre, sans rien sélectionner ni modifier. */
    function showCurrent() {
      var cur = currentSeries();
      if (!cur) return;
      if (!seriesMatches(cur)) {
        toast('La série actuelle est masquée par la recherche ou les filtres actifs : effacez-les pour la voir.', 'info');
        return;
      }
      var uid = cur.universeId;
      if (anyActive()) state.collapsedActive[uid] = false; else state.expanded[uid] = true;
      var row = computeView().rows.filter(function (r) { return r.universe.universeId === uid; })[0];
      if (!row) return;
      var at = (anyActive() ? row.matched : row.all).indexOf(cur);
      var need = Math.ceil((at + 1) / MAX_ROWS) * MAX_ROWS;
      if (need > (state.rowLimits[uid] || MAX_ROWS)) state.rowLimits[uid] = need;
      state.navKey = 'row-' + cur.seriesId;
      renderTable();
      var tr = dom.tbody.querySelector('tr.dm-catalog-srow[data-dm-focus-key="row-' + cur.seriesId.replace(/["\\]/g, '\\$&') + '"]');
      if (!tr) return;
      tr.classList.add('dm-catalog-srow--flash');
      focusItem(tr);
      tr.scrollIntoView({ block: 'center' });
    }

    /* --- Aperçu de la série sélectionnée -------------------------------------------- */

    function renderPreview() {
      if (basket && N && N.enabled(navigation)) { dom.preview.hidden = true; return; }
      dom.preview.textContent = '';
      var s = state.selectedSeriesId ? index.seriesById[state.selectedSeriesId] : null;
      var head = h('div', { className: 'dm-catalog-preview__head' }, [
        h('h2', { className: 'dm-catalog-preview__title', text: 'Série sélectionnée' })
      ]);
      if (!s) {
        append(dom.preview, [head, h('div', { className: 'dm-catalog-preview__empty' }, [
          h('span', { className: 'dm-catalog-empty__icon' }, icon('cursor')),
          h('p', { className: 'dm-catalog-empty__title', text: 'Aucune série sélectionnée' }),
          h('p', { className: 'dm-catalog-empty__text', text: 'Dépliez un univers ou lancez une recherche, puis cliquez sur « Sélectionner » pour afficher les métadonnées ici avant de confirmer.' })
        ])]);
        if (state.notice) append(dom.preview, noticeNode(state.notice));
        return;
      }
      var md = s.metadata || {};
      var universe = state.universes.filter(function (u) { return u.universeId === s.universeId; })[0];
      var cur = currentSeries();
      var isCurrent = !!(state.context && state.context.currentSeriesId === s.seriesId);
      var body = h('div', { className: 'dm-catalog-preview__body dm-ui-scroll' }, [
        h('div', { className: 'dm-catalog-preview__id' }, [
          h('span', { className: 'dm-catalog-ticker dm-catalog-ticker--lg', text: s.ticker }),
          h('p', { className: 'dm-catalog-preview__label', text: s.label }),
          h('div', { className: 'dm-catalog-preview__chips' }, [
            h('span', { className: 'dm-catalog-uchip' }, [h('span', { className: 'dm-catalog-uchip__k', text: 'Univers' }), s.universeId]),
            statusBadge(md.dataStatus),
            isCurrent ? h('span', { className: 'dm-ui-badge dm-ui-badge--info', text: 'Série actuelle' }) : null
          ]),
          s.description ? h('p', { className: 'dm-catalog-preview__desc', text: s.description }) : null
        ]),
        matchNote(s),
        sampleChart(s),
        metaList([
          ['Fréquence MAJ', U.formatFrequency(md.updateFrequency), !md.updateFrequency],
          ['Fréquence d\'observation', U.formatFrequency(md.observationFrequency), !md.observationFrequency],
          ['Début', U.formatDate(md.coverageStart || null), !md.coverageStart],
          ['Fin', U.formatDate(md.coverageEnd || null), !md.coverageEnd],
          ['Unité', md.unit ? C.UNIT_LABELS[md.unit] || md.unit : M.missingValue, !md.unit],
          ['Devise', md.currency || M.missingValue, !md.currency],
          ['Source', md.source || M.missingValue, !md.source],
          ['Dernière extraction', U.formatDate(md.lastRefreshAt || null), !md.lastRefreshAt],
          ['Statut de l\'univers', universe ? U.formatDataStatus(universe.updateStatus) : M.missingValue, !universe],
          ['ID série', s.seriesId, false, true]
        ]),
        state.context && !isCurrent ? compatibility(s, cur) : null
      ]);
      // série déjà reliée : la confirmer RELIT ses dernières valeurs (seul moyen d'actualiser une liaison ; même circuit
      // que le remplacement, liaison et identifiants inchangés) — retour utilisateur du 20/10
      var confirmLabel = state.context ? (isCurrent ? 'Actualiser les valeurs' : 'Confirmer le remplacement') : 'Utiliser cette série';
      var actions = h('div', { className: 'dm-catalog-preview__actions' }, [
        isCurrent ? h('p', { className: 'dm-catalog-preview__same' }, [icon('info', 'dm-catalog-icon--xs'), 'Cette série est déjà reliée : « Actualiser les valeurs » relit ses dernières valeurs dans le DataLoader.']) : null,
        state.notice ? noticeNode(state.notice) : null,
        h('div', { className: 'dm-catalog-preview__buttons' }, [
          h('button', { type: 'button', className: 'dm-ui-btn', 'data-dm-action': 'clear-selection', 'data-dm-focus-key': 'clear-selection' }, 'Désélectionner'),
          h('button', {
            type: 'button', className: 'dm-ui-btn dm-ui-btn--primary dm-catalog-preview__confirm', 'data-dm-action': 'confirm',
            'data-dm-focus-key': 'confirm'
          }, [icon('check', 'dm-catalog-icon--sm'), confirmLabel])
        ])
      ]);
      append(dom.preview, [head, body, actions]);
    }

    /** Série trouvée par synonyme, mot proche ou approximation : à vérifier avant de confirmer. */
    function matchNote(s) {
      var k = matchKind(s);
      if (k === null || k < KIND.SYNONYM) return null;
      var reason = state.matcher.reasons[index.pos[s.seriesId]] || KIND_BADGES[k].title;
      return h('p', { className: 'dm-catalog-matchnote dm-catalog-matchnote--' + KIND_BADGES[k].tone, 'data-dm-role': 'match-note' }, [
        icon('warning', 'dm-catalog-icon--xs'),
        h('span', { text: reason + '. Ce n\'est pas une correspondance exacte : vérifiez le ticker et le champ avant de confirmer.' })
      ]);
    }

    function metaList(rows) {
      var dl = h('dl', { className: 'dm-catalog-meta' });
      rows.forEach(function (r) {
        append(dl, h('div', { className: 'dm-catalog-meta__row' }, [
          h('dt', { className: 'dm-catalog-meta__k', text: r[0] }),
          h('dd', { className: 'dm-catalog-meta__v' + (r[2] ? ' dm-catalog-missing' : '') + (r[3] ? ' dm-catalog-mono' : ''), text: r[1] })
        ]));
      });
      return dl;
    }

    /** Contrôle de cohérence avec la série actuelle (cadrage § 8.6) — informatif. */
    function compatibility(s, cur) {
      var box = h('div', { className: 'dm-catalog-compat' }, h('p', { className: 'dm-catalog-compat__title', text: 'Comparaison avec la série actuelle' }));
      if (!state.context.currentSeriesId) {
        append(box, h('p', { className: 'dm-catalog-compat__row dm-catalog-compat__row--info' }, [icon('info', 'dm-catalog-icon--xs'), 'La liaison n\'a pas de série actuelle : aucune comparaison possible.']));
        return box;
      }
      if (!cur) {
        append(box, h('p', { className: 'dm-catalog-compat__row dm-catalog-compat__row--warn' }, [icon('warning', 'dm-catalog-icon--xs'), 'Série actuelle introuvable : comparaison impossible.']));
        return box;
      }
      var a = s.metadata || {}, b = cur.metadata || {};
      var line = function (label, va, vb, fmt) {
        var known = va && vb;
        var same = known && va === vb;
        var tone = !known ? 'info' : same ? 'ok' : 'warn';
        return h('p', { className: 'dm-catalog-compat__row dm-catalog-compat__row--' + tone }, [
          icon(tone === 'ok' ? 'check' : tone === 'warn' ? 'warning' : 'info', 'dm-catalog-icon--xs'),
          h('span', { className: 'dm-catalog-compat__label', text: label }),
          h('span', { text: !known ? 'Non comparable (' + M.missingValue.toLowerCase() + ')' : same ? 'Identique (' + fmt(va) + ')' : fmt(vb) + ' → ' + fmt(va) })
        ]);
      };
      append(box, [
        line('Unité', a.unit, b.unit, function (v) { return C.UNIT_LABELS[v] || v; }),
        line('Fréquence MAJ', a.updateFrequency, b.updateFrequency, U.formatFrequency),
        line('Devise', a.currency, b.currency, function (v) { return v; })
      ]);
      if (a.unit && b.unit && a.unit !== b.unit) {
        append(box, h('p', { className: 'dm-catalog-compat__note', text: 'Unité différente : l\'élément pourrait mélanger des grandeurs incompatibles.' }));
      }
      return box;
    }

    function sampleChart(s) {
      var pts = Array.isArray(s.samplePoints) ? s.samplePoints : [];
      var fig = h('figure', { className: 'dm-catalog-chart' });
      if (pts.length < 2 && state.loadPoints && !s.pointsLoaded) {
        // échantillon chargé à la demande (24 fins de mois), puis l'aperçu est redessiné
        append(fig, h('p', { className: 'dm-catalog-missing', text: s.pointsError || 'Chargement de l\'échantillon…' }));
        if (!state.pointsPending[s.seriesId] && !s.pointsError) {
          state.pointsPending[s.seriesId] = true;
          Promise.resolve(state.loadPoints(U.clone(s))).then(function (points) {
            s.samplePoints = Array.isArray(points) ? points : [];
            s.pointsLoaded = true;
          }, function (err) {
            s.pointsError = 'Échantillon indisponible : ' + ((err && err.message) || M.unexpectedError);
          }).then(function () {
            delete state.pointsPending[s.seriesId];
            if (!state.destroyed && state.selectedSeriesId === s.seriesId) renderPreview();
          });
        }
        return fig;
      }
      if (pts.length < 2) {
        append(fig, h('p', { className: 'dm-catalog-missing', text: 'Échantillon : ' + M.missingValue.toLowerCase() }));
        return fig;
      }
      var vals = pts.map(function (p) { return p.value; });
      var min = Math.min.apply(null, vals), max = Math.max.apply(null, vals), span = max - min || 1;
      var W = 320, H = 110, PX = 4, PY = 10;
      var coords = vals.map(function (v, i) {
        return (PX + i / (vals.length - 1) * (W - 2 * PX)).toFixed(1) + ',' + (PY + (1 - (v - min) / span) * (H - 2 * PY)).toFixed(1);
      });
      var NS = 'http://www.w3.org/2000/svg';
      var svgEl = document.createElementNS(NS, 'svg');
      svgEl.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
      svgEl.setAttribute('preserveAspectRatio', 'none');
      svgEl.setAttribute('class', 'dm-catalog-chart__svg');
      svgEl.setAttribute('role', 'img');
      svgEl.setAttribute('aria-label', 'Échantillon de ' + pts.length + ' points, de ' + formatSample(min, s) + ' à ' + formatSample(max, s));
      [0.25, 0.5, 0.75].forEach(function (r) {
        var g = document.createElementNS(NS, 'line');
        g.setAttribute('x1', 0); g.setAttribute('x2', W); g.setAttribute('y1', PY + r * (H - 2 * PY)); g.setAttribute('y2', PY + r * (H - 2 * PY));
        g.setAttribute('class', 'dm-catalog-chart__grid');
        svgEl.appendChild(g);
      });
      var area = document.createElementNS(NS, 'polygon');
      area.setAttribute('points', PX + ',' + (H - PY) + ' ' + coords.join(' ') + ' ' + (W - PX) + ',' + (H - PY));
      area.setAttribute('class', 'dm-catalog-chart__area');
      var line = document.createElementNS(NS, 'polyline');
      line.setAttribute('points', coords.join(' '));
      line.setAttribute('class', 'dm-catalog-chart__line');
      svgEl.appendChild(area); svgEl.appendChild(line);
      var last = pts[pts.length - 1];
      append(fig, [
        h('figcaption', { className: 'dm-catalog-chart__cap' }, [
          h('span', { text: 'Fins de mois · ' + pts.length + ' points' }),
          h('span', { className: 'dm-catalog-chart__last' }, ['Dernière : ', h('strong', { text: formatSample(last.value, s) })])
        ]),
        svgEl,
        h('div', { className: 'dm-catalog-chart__axis' }, [
          h('span', { text: U.formatDate(pts[0].date) }),
          h('span', { text: 'min ' + formatSample(min, s) + ' · max ' + formatSample(max, s) }),
          h('span', { text: U.formatDate(last.date) })
        ])
      ]);
      return fig;
    }

    function noticeNode(n) {
      return h('div', { className: 'dm-catalog-notice dm-catalog-notice--' + n.tone, role: 'status' }, [
        icon(n.tone === 'danger' ? 'warning' : 'info', 'dm-catalog-icon--sm'), h('p', { text: n.text })
      ]);
    }

    /* --- Interactions ------------------------------------------------------------------ */

    function handleClick(ev) {
      if (basket && N && N.enabled(navigation)) {
        var uni = ev.target.closest('[data-cs-universe]');
        if (uni) { navigation.universe = uni.getAttribute('data-cs-universe') || null; renderTable(); return; }
        var act = DM.catalogSeries.action(ev, basket, navigation.data, groupedSeries());
        if (act) {
          if (act !== 'input') { if (act === 'more') groupLimit += MAX_ROWS; state.selectedSeriesId = Array.from(basket.selected.keys())[0] || null; renderTable(); }
          return;
        }
      }
      var nav = ev.target.closest('[data-catalog-mode],[data-catalog-path],[data-act="retry"]');
      if (nav && rootElement.contains(nav) && N && N.enabled(navigation)) {
        if (nav.hasAttribute('data-catalog-mode')) {
          N.setMode(navigation, nav.getAttribute('data-catalog-mode')); renderTable();
        } else if (nav.hasAttribute('data-catalog-path')) {
          N.select(navigation, nav.getAttribute('data-catalog-path'));
          state.query = ''; dom.search.value = ''; applySearch(); renderTable();
        } else if (opts.reload && !nav.disabled) {
          reloadCatalogue().catch(function () {});
        }
        return;
      }
      var el = ev.target.closest('[data-dm-action]');
      if (!el || !rootElement.contains(el) || el.disabled) return;
      var action = el.getAttribute('data-dm-action');
      // Toute action qui recalcule la liste part de la saisie visible, jamais d'une recherche périmée.
      if (FLUSHING_ACTIONS.indexOf(action) !== -1) flushPendingSearch();
      switch (action) {
        case 'toggle-universe': {
          // Un clic sur une ligne d'univers la déplie ; ignorer les clics sur une ligne de série imbriquée.
          var uid = el.getAttribute('data-dm-universe-id');
          toggleUniverse(uid);
          break;
        }
        case 'select-series':
          state.navKey = 'row-' + el.getAttribute('data-dm-series-id');
          selectSeries(el.getAttribute('data-dm-series-id'));
          break;
        case 'show-more': {
          var mid = el.getAttribute('data-dm-universe-id');
          state.rowLimits[mid] = (state.rowLimits[mid] || MAX_ROWS) + MAX_ROWS;
          renderTable();
          break;
        }
        case 'show-current':
          showCurrent();
          break;
        case 'clear-search':
          setQuery('');
          dom.search.focus();
          break;
        case 'toggle-field': {
          var key = el.getAttribute('data-field');
          state.fields[key] = !state.fields[key];
          applySearch();
          break;
        }
        case 'toggle-status': {
          var st = el.getAttribute('data-status');
          var i = state.filters.statuses.indexOf(st);
          if (i === -1) state.filters.statuses.push(st); else state.filters.statuses.splice(i, 1);
          onFiltersChanged();
          break;
        }
        case 'reset-filters':
          state.filters = emptyFilters(state.filters.hideEmpty);
          onFiltersChanged();
          break;
        case 'clear-filter': {
          var fk = el.getAttribute('data-filter');
          if (fk === 'statuses') state.filters.statuses = [];
          else if (Object.prototype.hasOwnProperty.call(state.filters, fk)) state.filters[fk] = '';
          onFiltersChanged();
          break;
        }
        case 'sort': {
          var k = el.getAttribute('data-sort');
          if (state.sort.key === k) state.sort.dir = state.sort.dir === 'asc' ? 'desc' : 'asc';
          else state.sort = { key: k, dir: SORTABLE[k].type === 'text' ? 'asc' : (k === 'updateStatus' ? 'asc' : 'desc'), custom: true };
          renderTable();
          break;
        }
        case 'expand-all':
        case 'collapse-all': {
          var view = computeView();
          var open = action === 'expand-all';
          view.rows.forEach(function (r) {
            if (view.active) state.collapsedActive[r.universe.universeId] = !open;
            else state.expanded[r.universe.universeId] = open;
          });
          renderTable();
          break;
        }
        case 'clear-selection':
          state.selectedSeriesId = null;
          state.notice = null;
          renderTable();
          renderPreview();
          break;
        case 'confirm':
          confirmSelection();
          break;
        case 'cancel':
          cancel();
          break;
        default:
          break;
      }
    }

    function handleInput(ev) {
      if (ev.target === dom.search) {
        clearTimeout(state.timers.search);
        state.query = dom.search.value;
        dom.clear.hidden = !state.query;
        state.timers.search = setTimeout(guard(applySearch), SEARCH_DELAY_MS);
        renderPending();
      }
    }

    function handleChange(ev) {
      if (basket && N && N.enabled(navigation) && DM.catalogSeries.action(ev, basket, navigation.data, groupedSeries())) {
        state.selectedSeriesId = Array.from(basket.selected.keys())[0] || null; renderTable(); return;
      }
      var t = ev.target;
      if (t === dom.search) return;
      if (t === dom.broad) {
        state.broad = dom.broad.checked;
        applySearch();
        return;
      }
      if (t === dom.regex) {
        state.regex = dom.regex.checked;
        applySearch();   // repart de la saisie courante : la temporisation éventuelle est absorbée
        return;
      }
      var f = t.getAttribute && t.getAttribute('data-dm-filter');
      if (!f) return;
      flushPendingSearch();
      if (f === 'hideEmpty') state.filters.hideEmpty = t.checked;
      else state.filters[f] = t.value;
      onFiltersChanged();
    }

    function handleKeydown(ev) {
      if (ev.target === dom.search) {
        if (ev.key === 'Enter') { ev.preventDefault(); clearTimeout(state.timers.search); applySearch(); }
        else if (ev.key === 'Escape' && dom.search.value) { ev.preventDefault(); setQuery(''); }
        return;
      }
      // Lignes de la liste (univers et séries) : navigation au clavier ; les boutons restent accessibles.
      var item = ev.target.closest && ev.target.closest('tr.dm-catalog-urow, tr.dm-catalog-srow');
      if (item && ev.target === item) handleListKeydown(ev, item);
    }

    function setQuery(q) {
      clearTimeout(state.timers.search);
      state.query = q;
      dom.search.value = q;
      applySearch();
    }

    function searchPending() { return state.timers.search !== null; }

    /** Calcule la recherche sur la saisie courante (sans rendu). Une seule exécution par appel. */
    function runSearch() {
      clearTimeout(state.timers.search);
      state.timers.search = null;
      stopRegexRun(false);   // une nouvelle recherche remplace celle en cours
      state.searchSeq += 1;
      state.appliedQuery = state.query;
      state.collapsedActive = {};
      state.rowLimits = {};
      var next = null, error = null;
      if (!FIELDS.some(function (f) { return state.fields[f.key]; })) {
        error = { code: E.INVALID_VALUE, message: 'Sélectionnez au moins un champ de recherche (Ticker, Nom ou Description).' };
      } else {
        var r = buildMatcher(state.query, state.regex);
        if (r.ok) next = r.value; else error = r.error;
      }
      var async = false;
      var t0 = Date.now();
      if (next && next.mode === 'text') evaluateText(next);
      if (next && next.mode === 'regex') {
        // Regex : évaluée dans le Worker ; d'ici sa réponse, l'ancienne liste reste affichée, marquée « en cours ».
        if (startRegexRun(next)) async = true;
        else next.matches = evaluateRegexSync(next);
      }
      if (!async) {
        state.matcher = next;
        state.searchError = error;
      }
      if (state.onSearch) {
        try {
          state.onSearch({ seq: state.searchSeq, query: state.appliedQuery, regex: state.regex, async: async, error: error ? error.code : null,
            ms: async ? null : Date.now() - t0 });
        } catch (e) { /* une trace en échec ne doit pas casser la recherche */ }
      }
    }

    /* --- Regex : Worker avec budget de temps ----------------------------------------- */

    function activeFieldIndexes() {
      var out = [];
      FIELDS.forEach(function (f, i) { if (state.fields[f.key]) out.push(i); });
      return out;
    }

    /** Champs examinés par les regex, tronqués comme dans la page (FIELD_SCAN_MAX). */
    function regexRows() {
      if (!index.regexRows) {
        index.regexRows = state.series.map(function (s) {
          return FIELDS.map(function (f) { return fieldText(s, f).slice(0, FIELD_SCAN_MAX); });
        });
      }
      return index.regexRows;
    }

    function createWorker() {
      try {
        if (typeof Worker !== 'function' || typeof Blob !== 'function' || !window.URL || !URL.createObjectURL) return null;
        var url = URL.createObjectURL(new Blob(['(' + regexWorkerMain.toString() + ')();'], { type: 'text/javascript' }));
        var w = new Worker(url);
        w.__dmUrl = url;
        w.onmessage = guard(onWorkerMessage);
        w.onerror = function (ev) { if (ev && ev.preventDefault) ev.preventDefault(); guard(onWorkerFailure)(); };
        w.postMessage({ type: 'rows', rows: regexRows() });
        return w;
      } catch (e) {
        return null;
      }
    }

    function killWorker() {
      if (!state.worker) return;
      state.worker.terminate();
      URL.revokeObjectURL(state.worker.__dmUrl);
      state.worker = null;
    }

    function startRegexRun(matcher) {
      if (state.workerUnavailable) return false;
      if (!state.worker) state.worker = createWorker();
      if (!state.worker) { state.workerUnavailable = true; return false; }
      var seq = state.searchSeq;
      state.regexRun = { seq: seq, matcher: matcher, startedAt: Date.now() };
      state.worker.postMessage({ type: 'search', seq: seq, pattern: matcher.pattern, fields: activeFieldIndexes() });
      state.timers.regex = setTimeout(guard(function () { onRegexTimeout(seq); }), state.regexBudgetMs);
      return true;
    }

    /** Abandonne la regex en cours : le Worker, occupé, est terminé (il sera recréé au besoin). */
    function stopRegexRun(always) {
      clearTimeout(state.timers.regex);
      state.timers.regex = null;
      if (state.regexRun || always) killWorker();
      state.regexRun = null;
    }

    /** Repli sans Worker : évaluation dans la page, protégée seulement par le filtre des motifs imbriqués. */
    function evaluateRegexSync(matcher) {
      var flags = new Uint8Array(state.series.length);
      var fields = activeFieldIndexes();
      regexRows().forEach(function (row, i) {
        for (var f = 0; f < fields.length; f++) { if (matcher.test(row[fields[f]])) { flags[i] = 1; break; } }
      });
      return flags;
    }

    function finishRegexRun(matcher, error) {
      clearTimeout(state.timers.regex);
      state.timers.regex = null;
      state.regexRun = null;
      state.matcher = error ? null : matcher;
      state.searchError = error;
      state.collapsedActive = {};
      state.rowLimits = {};
      renderSearchMeta();
      renderPending();
      renderFilters();
      renderTable();
    }

    function onWorkerMessage(ev) {
      var d = ev.data || {};
      var run = state.regexRun;
      if (state.destroyed || !run || d.seq !== run.seq) return;   // réponse d'une recherche remplacée : ignorée
      if (d.error) {
        finishRegexRun(null, { code: E.REGEX_INVALID, message: 'Expression régulière invalide — ' + d.error + '.' });
        return;
      }
      var flags = new Uint8Array(state.series.length);
      d.matches.forEach(function (i) { flags[i] = 1; });
      run.matcher.matches = flags;
      finishRegexRun(run.matcher, null);
    }

    function onRegexTimeout(seq) {
      if (state.destroyed || !state.regexRun || state.regexRun.seq !== seq) return;
      killWorker();
      finishRegexRun(null, {
        code: E.REGEX_INVALID,
        message: 'Expression trop coûteuse : évaluation interrompue après ' + (state.regexBudgetMs / 1000).toLocaleString('fr-FR') +
          ' s (retours arrière excessifs probables, ex. « (a|aa)+ »). Simplifiez-la : ancres ^ et $, classes de caractères, alternatives qui ne se recouvrent pas.',
        details: { reason: 'timeout' }
      });
    }

    /** Worker refusé par le navigateur : repli synchrone pour la regex en attente et les suivantes. */
    function onWorkerFailure() {
      state.workerUnavailable = true;
      var run = state.regexRun;
      killWorker();
      if (state.destroyed || !run) return;
      run.matcher.matches = evaluateRegexSync(run.matcher);
      finishRegexRun(run.matcher, null);
    }

    function applySearch() {
      runSearch();
      renderSearchMeta();
      renderPending();
      renderFilters();
      renderTable();
    }

    /** Une saisie encore temporisée est appliquée tout de suite (sans rendu du tableau : l'appelant le fait). */
    function flushPendingSearch() {
      if (!searchPending()) return false;
      runSearch();
      renderSearchMeta();
      renderPending();
      renderFilters();
      return true;
    }

    /** Signale une saisie pas encore appliquée : les résultats affichés correspondent à l'ancienne saisie. */
    function renderPending() {
      var waiting = searchPending();
      var running = !waiting && !!state.regexRun;
      var stale = waiting || running;
      dom.results.classList.toggle('dm-catalog-results--stale', stale);
      dom.results.setAttribute('aria-busy', stale ? 'true' : 'false');
      dom.searchStatus.hidden = !stale;
      dom.searchStatus.textContent = waiting
        ? 'Recherche en attente : les résultats seront mis à jour à la fin de la saisie (Entrée pour appliquer tout de suite).'
        : running ? 'Expression régulière en cours d\'évaluation… La liste affichée est celle de la recherche précédente.' : '';
    }

    function onFiltersChanged() {
      state.collapsedActive = {};
      state.rowLimits = {};
      renderFilters();
      renderTable();
    }

    function toggleUniverse(uid) {
      if (!uid) return;
      var active = anyActive();
      if (active) state.collapsedActive[uid] = !state.collapsedActive[uid];
      else state.expanded[uid] = !state.expanded[uid];
      renderTable();
    }

    function selectSeries(seriesId) {
      if (!seriesId || !index.seriesById[seriesId]) return;
      state.selectedSeriesId = seriesId;
      if (basket && N && N.enabled(navigation)) {
        DM.catalogSeries.choose(basket, index.seriesById[seriesId], !basket.selected.has(seriesId));
        state.selectedSeriesId = Array.from(basket.selected.keys())[0] || null;
      }
      state.notice = null;
      renderTable();
      renderPreview();
    }

    function confirmSelection() {
      if (state.context && basket && DM.catalogSeries.blockReason(basket)) { toast(DM.catalogSeries.blockReason(basket), 'warning'); return; }
      var s = state.selectedSeriesId ? index.seriesById[state.selectedSeriesId] || basket && basket.selected.get(state.selectedSeriesId) : null;
      if (!s) return;
      var detail = { seriesId: s.seriesId, universeId: s.universeId, context: state.context ? U.clone(state.context) : null };
      if (basket && N && N.enabled(navigation)) detail.seriesIds = Array.from(basket.selected.keys());
      var r = U.requestIntent(C.EVENTS.CATALOG_SERIES_CHOSEN, detail);
      if (r.handled) {
        state.notice = { tone: 'success', text: 'Sélection transmise : ' + s.ticker + '.' };
      } else {
        state.notice = {
          tone: 'info',
          text: 'Sélection prête : ' + s.ticker + ' (' + s.universeId + '). ' + M.connectionLater +
            (state.context ? ' — aucune liaison n\'a été modifiée.' : '.')
        };
      }
      renderPreview();
      if (basket && N && N.enabled(navigation)) toast(state.notice.text, state.notice.tone);
      var btn = dom.preview.querySelector('[data-dm-focus-key="confirm"]');
      if (btn) btn.focus();
    }

    function groupedSeries() {
      var source = state.series;
      if (!state.appliedQuery.trim()) {
        if (N.mode(navigation) === 'categories') source = N.filter(navigation, source) || [];
        else source = navigation.universe ? source.filter(function (s) { return s.universeId === navigation.universe; }) : [];
      }
      return source.filter(seriesMatches);
    }
    function renderGroupedCatalogue() {
      if (!basket || !N || !N.enabled(navigation)) return false;
      rootElement.classList.add('dm-catalog-v2');
      dom.tableWrap.hidden = dom.resultbar.hidden = dom.empty.hidden = true;
      dom.displayMode.innerHTML = N.switchHtml(navigation);
      dom.navigation.innerHTML = N.html(navigation, !!opts.reload);
      var CS = DM.catalogSeries, body = '', records = groupedSeries();
      if (state.searchError) body = '<p role="alert">' + CS.esc(state.searchError.message) + '</p>';
      else if (!state.appliedQuery.trim() && N.mode(navigation) === 'universes' && !navigation.universe) body = N.universesHtml(navigation);
      else if (!state.appliedQuery.trim() && N.mode(navigation) === 'categories' && N.path(navigation).length < 3) body = '';
      else {
        if (!state.appliedQuery.trim() && N.mode(navigation) === 'universes') body = '<button type="button" class="dm-ui-btn" data-cs-universe="">‹ Univers</button>';
        body += records.length ? CS.html(records, basket, groupLimit) : '<p role="status">Aucune série correspondante.</p>';
      }
      dom.grouped.innerHTML = body;
      dom.basketDock.hidden = !basket.selected.size;
      dom.basketDock.innerHTML = CS.tray(basket) + (basket.selected.size ? '<button type="button" class="dm-ui-btn dm-ui-btn--primary" data-dm-action="confirm">' + (state.context ? 'Confirmer la série' : 'Copier les identifiants (' + basket.selected.size + ')') + '</button>' : '');
      CS.paint(dom.grouped);
      return true;
    }

    function cancel() {
      var r = U.requestIntent(C.EVENTS.CATALOG_CANCEL, { context: state.context ? U.clone(state.context) : null });
      if (!r.handled) toast('Retour au Workspace — ' + M.connectionLater.toLowerCase() + '. Aucune liaison modifiée.', 'info');
    }

    function toast(text, tone) {
      clearTimeout(state.timers.toast);
      dom.toast.textContent = '';
      dom.toast.className = 'dm-catalog-toast dm-catalog-toast--' + (tone || 'info');
      append(dom.toast, [icon(tone === 'danger' ? 'warning' : 'info', 'dm-catalog-icon--sm'), h('span', { text: text })]);
      dom.toast.hidden = false;
      state.timers.toast = setTimeout(function () { dom.toast.hidden = true; }, TOAST_MS);
    }

    function focusedKey() {
      var a = document.activeElement;
      return a && rootElement.contains(a) ? a.getAttribute('data-dm-focus-key') : null;
    }
    function restoreFocus(key) {
      if (!key) return;
      var n = rootElement.querySelector('[data-dm-focus-key="' + key.replace(/["\\]/g, '\\$&') + '"]');
      if (n && document.activeElement !== n) n.focus();
    }
  }

  /** Shared bounded regex search for the table sidebar; same validator and Worker as the catalogue.
   * Cancellation settles the promise and terminates its Worker, including an expensive expression.
   * No synchronous fallback: a refused Worker must never freeze the editing thread.
   */
  function searchRegex(query, series, universes) {
    var worker = null, url = null, timer = null, settle, done = false;
    var promise = new Promise(function (resolve) { settle = resolve; });
    function finish(result) {
      if (done) return;
      done = true; clearTimeout(timer);
      if (worker) worker.terminate();
      if (url) URL.revokeObjectURL(url);
      settle(result);
    }
    var checked = buildMatcher(query, true);
    if (!checked.ok) finish({ error: checked.error.message });
    else if (!checked.value) finish({ matches: series });
    else {
      try {
        url = URL.createObjectURL(new Blob(['(' + regexWorkerMain.toString() + ')();'], { type: 'text/javascript' }));
        worker = new Worker(url);
        worker.onmessage = function (e) {
          var m = e.data;
          finish(m.error ? { error: 'Expression régulière invalide : ' + m.error } : { matches: m.matches.map(function (i) { return series[i]; }) });
        };
        worker.onerror = function (e) { e.preventDefault(); finish({ error: 'Recherche regex indisponible : Worker refusé.' }); };
        worker.postMessage({ type: 'rows', rows: series.map(function (s) {
          var u = (universes || []).find(function (v) { return v.universeId === s.universeId; });
          return [s.ticker, s.label, s.description, s.field, s.universeId, u && u.label].map(function (v) { return String(v || '').slice(0, FIELD_SCAN_MAX); });
        }) });
        worker.postMessage({ type: 'search', seq: 1, pattern: checked.value.pattern, fields: [0, 1, 2, 3, 4, 5] });
        timer = setTimeout(function () { finish({ error: 'Expression trop coûteuse : recherche interrompue après ' + REGEX_TIME_BUDGET_MS + ' ms.' }); }, REGEX_TIME_BUDGET_MS);
      } catch (e) { finish({ error: 'Recherche regex indisponible : Worker refusé.' }); }
    }
    return { promise: promise, cancel: function () { finish({ cancelled: true }); } };
  }

  DM.catalog = { mount: mount, searchRegex: searchRegex };
})(window.DeckMaker = window.DeckMaker || {});
