/* ==========================================================================
   Trame — P10-11 : AXE X — dates (UTC, sans fuseau), formats de libellés, fenêtre de limites, graduations classiques et
   intelligentes. Fonctions PURES (aucun DOM, aucune écriture) : le rendu et l'export les appellent, les données ne changent
   jamais. Observations = points réellement présents ; jamais d'observation inventée, jamais la date du jour.
   Contrat (style.axisX, facultatif) : min/max (date ISO si xKind date), labelFormat, ticks {mode classic|smart, keepLast,
   majorStep/majorUnit, minorStep/minorUnit}. Absents = rendu historique (le moteur de rendu garde son chemin d'origine).
   ========================================================================== */
(function (DM) {
  'use strict';
  DM.workspace = DM.workspace || {};
  var MONTHS_SHORT = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
  var MONTHS_FULL = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  var DAY_MS = 86400000;

  /** Numéro de jour UTC (entier) d'une date ISO AAAA-MM-JJ valide, sinon null : indépendant des fuseaux et des heures d'été. */
  function dayNumber(iso) {
    if (typeof iso !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(iso.slice(0, 10)) || (iso.length > 10 && iso.charAt(10) !== 'T')) return null;
    var y = +iso.slice(0, 4), m = +iso.slice(5, 7), d = +iso.slice(8, 10), t = new Date(0);
    t.setUTCFullYear(y, m - 1, d); t.setUTCHours(0, 0, 0, 0);
    if (t.getUTCFullYear() !== y || t.getUTCMonth() !== m - 1 || t.getUTCDate() !== d) return null;
    return Math.round(t.getTime() / DAY_MS);
  }
  function parts(day) { var t = new Date(day * DAY_MS); return { y: t.getUTCFullYear(), m: t.getUTCMonth(), d: t.getUTCDate() }; }
  function fromParts(y, m, d) { var t = new Date(0); t.setUTCFullYear(y, m, d); t.setUTCHours(0, 0, 0, 0); return Math.round(t.getTime() / DAY_MS); }
  function monthEnd(y, m) { return fromParts(y, m + 1, 0); }
  /** Décalage de n mois / années en conservant le « jour de fin de mois » (31 janv. + 1 mois = 28/29 févr.). */
  function shift(day, n, unit) {
    if (unit === 'days') return day + n;
    var p = parts(day), months = unit === 'years' ? n * 12 : n, total = p.y * 12 + p.m + months, y = Math.floor(total / 12), m = ((total % 12) + 12) % 12;
    var wasEnd = p.d === parts(monthEnd(p.y, p.m)).d;
    return wasEnd ? monthEnd(y, m) : Math.min(fromParts(y, m, p.d), monthEnd(y, m));
  }
  function two(n) { return n < 10 ? '0' + n : String(n); }
  /** Libellé d'une date selon labelFormat : day (JJ/MM/AAAA), monthYear (janv 26, rendu historique), full (janvier 2026), year. */
  function formatDate(day, fmt) {
    var p = parts(day);
    if (fmt === 'day') return two(p.d) + '/' + two(p.m + 1) + '/' + p.y;
    if (fmt === 'year') return String(p.y);
    if (fmt === 'full') return MONTHS_FULL[p.m] + ' ' + p.y;
    return MONTHS_SHORT[p.m].replace('.', '') + ' ' + two(p.y % 100);
  }
  /** Catégories : nom complet, ou abrégé (au-delà de 10 caractères : 9 + « … », comme le POC). Jamais modifié en date ou nombre. */
  function formatCategory(text, fmt) {
    var s = String(text);
    return fmt === 'short' && s.length > 10 ? s.slice(0, 9) + '…' : s;
  }

  /** Observations dont la date tient dans [min, max] (ISO, null = ouvert). Affichage seul : rien n'est supprimé du modèle. */
  function windowOf(items, ax) {
    var lo = ax && typeof ax.min === 'string' ? dayNumber(ax.min) : null, hi = ax && typeof ax.max === 'string' ? dayNumber(ax.max) : null;
    return items.filter(function (it) { return (lo === null || it.day >= lo) && (hi === null || it.day <= hi); });
  }

  /** Indices (dans items, ordre d'affichage) des graduations principales et secondaires.
      items : [{ day? }] observations visibles ; capacity : nombre maximal de libellés qui tiennent sans se chevaucher.
      classic : ancrage sur la 1re observation ; smart (keepLast ≠ false) : ancrage sur la DERNIÈRE observation réellement présente.
      Pas personnalisé (dates : unités jours / mois / années depuis l'ancre, ramené à l'observation la plus récente ≤ cible ;
      autres types : toutes les N observations). Chevauchements : écart minimal d'observations, compté depuis l'ancre. */
  function selectTicks(items, ax, xKind, capacity) {
    var t = (ax && ax.ticks) || {}, n = items.length, smart = t.mode === 'smart' && t.keepLast !== false;
    var out = { major: [], minor: [] };
    if (!n) return out;
    var cap = Math.max(1, Math.floor(capacity));
    var minGap = Math.max(1, Math.ceil(n / cap));
    var isDate = xKind === 'date' && items.every(function (it) { return typeof it.day === 'number'; });
    function byStep(step, unit) {
      var idx = [], anchorI = smart ? n - 1 : 0;
      if (isDate && unit && step) {
        var seen = {}, k;
        for (k = 0; k < 10000; k++) {
          var target = shift(items[anchorI].day, (smart ? -k : k) * step, unit);
          if (smart ? target < items[0].day : target > items[n - 1].day) break;
          var j = -1;
          for (var q = 0; q < n; q++) if (items[q].day <= target && (j === -1 || items[q].day >= items[j].day)) j = q;
          if (j >= 0 && !seen[j]) { seen[j] = true; idx.push(j); }
        }
      } else {
        var every = step ? Math.max(1, Math.round(step)) : minGap;
        for (var i = anchorI; smart ? i >= 0 : i < n; i += smart ? -every : every) idx.push(i);
      }
      return idx;
    }
    var major = byStep(t.majorStep || null, t.majorUnit || (isDate && t.majorStep ? 'months' : null));
    var kept = [];
    major.forEach(function (i) { if (!kept.length || Math.abs(i - kept[kept.length - 1]) >= minGap) kept.push(i); });   // depuis l'ancre
    out.major = kept.slice().sort(function (a, b) { return a - b; });
    var set = {}; out.major.forEach(function (i) { set[i] = true; });
    var minor = t.minorStep ? byStep(t.minorStep, t.minorUnit || (isDate ? 'months' : null)) : (n <= cap * 4 ? items.map(function (_, i) { return i; }) : []);
    out.minor = minor.filter(function (i) { return !set[i]; }).sort(function (a, b) { return a - b; });
    return out;
  }

  /* --- P12-30 : disposition intelligente des libellés d'un axe X de dates -------------------------------------------------
     Fonction PURE (aucun DOM) : cadence calendaire régulière, orientation et taille choisies sur des largeurs réelles (métriques
     Calibri, facteur par police) : même résultat à tous les zooms et dans l'export (port exact : trame/axe_libelles.py).
     Seuls les libellés sont choisis : ni date, ni valeur, ni position d'observation ne changent. */
  var EM = { ' ': 226, '.': 252, '/': 386, '-': 306, 'a': 479, 'b': 525, 'c': 423, 'd': 525, 'e': 498, 'f': 305, 'g': 471, 'h': 525, 'i': 230, 'j': 239,
    'k': 455, 'l': 230, 'm': 799, 'n': 525, 'o': 527, 'p': 525, 'q': 525, 'r': 349, 's': 391, 't': 335, 'u': 525, 'v': 452, 'w': 715, 'x': 433, 'y': 453,
    'z': 395, 'é': 498, 'û': 525, 'à': 479 };
  var FAMILY = { 'arial': 1.11, 'segoe ui': 1.08, 'verdana': 1.29, 'georgia': 1.13, 'times new roman': 1.02, 'consolas': 1.35, 'cambria': 1.08 };
  var MIN_FONT = 7, GAPS = { auto: 4, dense: 2, sparse: 7 }, MONTH_STEPS = [1, 2, 3, 4, 6, 12, 24, 36, 48, 60, 120, 240, 600, 1200];
  function measure(text, fs, family, bold) {
    var t = String(text), s = 0;
    for (var i = 0; i < t.length; i++) { var c = t.charAt(i); s += c >= '0' && c <= '9' ? 507 : (EM[c] || 550); }
    return s / 1000 * fs * (FAMILY[String(family || '').toLowerCase()] || 1) * (bold ? 1.04 : 1);
  }
  /** Réglages style.axisX.labelLayout normalisés (absents = automatique). */
  function layoutOptions(ax) {
    var l = ax && ax.labelLayout && typeof ax.labelLayout === 'object' ? ax.labelLayout : {};
    return { density: l.density === 'sparse' || l.density === 'dense' ? l.density : 'auto',
      angle: l.angle === 0 || l.angle === 30 || l.angle === 45 || l.angle === 60 ? l.angle : 'auto',
      fontSizePt: typeof l.fontSizePt === 'number' && l.fontSizePt > 0 ? l.fontSizePt : null,
      minFontPt: typeof l.minFontPt === 'number' && l.minFontPt >= 6 ? l.minFontPt : MIN_FONT };
  }
  /** Observations représentant chaque période : la première de la période (ancrage au début) ou la dernière (ancrage à la fin). */
  function bucketed(days, unit, step, anchorEnd, time) {
    var n = days.length, anchor = days[anchorEnd ? n - 1 : 0], ap = parts(anchor), am = ap.y * 12 + ap.m;
    function key(d) {
      if (unit === 'obs') return null;
      if (unit === 'days') return Math.floor((d - anchor) / step);
      if (unit === 'weeks') return Math.floor(time ? (d - anchor) / (7 * step) : (Math.floor((d + 3) / 7) - Math.floor((anchor + 3) / 7)) / step);
      var p = parts(d);
      if (unit === 'years' && !time) return Math.floor((p.y - ap.y) / step);
      return Math.floor((p.y * 12 + p.m - am) / (unit === 'years' ? 12 * step : step));
    }
    var out = [], i, k, last;
    if (unit === 'obs') {
      for (i = anchorEnd ? n - 1 : 0; anchorEnd ? i >= 0 : i < n; i += anchorEnd ? -step : step) out.push(i);
      return out.sort(function (a, b) { return a - b; });
    }
    for (i = anchorEnd ? n - 1 : 0; anchorEnd ? i >= 0 : i < n; i += anchorEnd ? -1 : 1) {
      k = key(days[i]);
      if (k !== last) { out.push(i); last = k; }
    }
    return out.sort(function (a, b) { return a - b; });
  }
  function candidates(o) {
    var t = o.ticks || {}, anchorEnd = t.mode === 'smart' && t.keepLast !== false, out = [];
    if (t.majorStep) {   // intervalle principal manuel : graduations existantes conservées, textes à des multiples réguliers de cet intervalle
      var grid = selectTicks(o.days.map(function (d) { return { day: d }; }), { ticks: t }, 'date', o.days.length).major;
      for (var k = 1; k <= Math.max(1, grid.length); k++) {
        var sel = [];
        for (var i = anchorEnd ? grid.length - 1 : 0; anchorEnd ? i >= 0 : i < grid.length; i += anchorEnd ? -k : k) sel.push(grid[i]);
        out.push({ unit: t.majorUnit || 'months', step: k * t.majorStep, indices: sel.sort(function (a, b) { return a - b; }), grid: grid });
      }
      return out;
    }
    var list = [];
    if (o.fmt === 'year') [1, 2, 3, 4, 5, 10, 20, 25, 50, 100].forEach(function (s) { list.push(['years', s]); });
    else {
      if (o.fmt === 'day') (o.time ? [['days', 1], ['days', 2], ['weeks', 1], ['weeks', 2]] : [['obs', 1], ['weeks', 1], ['weeks', 2]]).forEach(function (c) { list.push(c); });
      MONTH_STEPS.forEach(function (s) { if (!(o.density === 'sparse' && s < 2)) list.push(['months', s]); });
    }
    list.forEach(function (c) { out.push({ unit: c[0], step: c[1], indices: bucketed(o.days, c[0], c[1], anchorEnd, o.time) }); });
    return out;
  }
  /** Les textes (centrés à l'horizontale, ancrés par leur fin s'ils sont inclinés) tiennent-ils ? -> décalage gauche requis, sinon null. */
  function fits(o, indices, labels, font, angle, gap) {
    var a = angle * Math.PI / 180, cos = Math.cos(a), sin = Math.sin(a), n = indices.length, extra = 0, xs, widths = [], i, j;
    for (i = 0; i < n; i++) widths.push(measure(labels[i], font, o.family, o.bold));
    for (var pass = 0; pass < 3; pass++) {
      xs = o.xs(extra);
      var over = 0;
      if (angle) for (i = 0; i < n; i++) over = Math.max(over, o.edge - (xs[indices[i]] - widths[i] * cos - font * sin * 0.3));
      if (over <= 0.01) break;
      extra += over;
      if (extra > o.maxExtra) return null;
    }
    var left = [];
    for (i = 0; i < n; i++) {
      var x = xs[indices[i]];
      // libellé horizontal d'une extrémité qui sortirait du graphique : aligné sur son bord (P11-38), tracé intact
      left.push(x - widths[i] / 2 < o.minX ? Math.max(x, o.minX) : x + widths[i] / 2 > o.maxX ? Math.min(x, o.maxX) - widths[i] : x - widths[i] / 2);
    }
    for (i = 0; i < n; i++) {
      for (j = i + 1; j < Math.min(n, i + 4); j++) {
        var dx = xs[indices[j]] - xs[indices[i]];
        if (angle) { if (dx * sin < font * 1.05 + gap / 4 && dx * cos < widths[j] + gap) return null; }
        else if (left[j] - (left[i] + widths[i]) < gap) return null;
      }
    }
    return { extra: extra, widest: n ? Math.max.apply(null, widths) : 0 };
  }
  /**
   * o : { days (strictement croissants), fmt, ticks, time, xs(extraGauche) -> positions (pt) de TOUTES les observations, minX, maxX,
   *       edge (bord du graphique, textes inclinés), maxExtra, maxHeight, font (pt de référence), fixed (taille imposée), minFont, angle, density, family, bold, label(index) }
   * -> { indices, angle, font, height (hauteur à réserver sous l'axe), extraLeft, unit, step, grid (graduations manuelles), fit }
   */
  function layoutDates(o) {
    var gap = GAPS[o.density] || GAPS.auto, angles = o.angle === 'auto' || o.angle === undefined ? [0, 30, 45, 60] : [o.angle];
    var min = Math.min(o.minFont || MIN_FONT, o.font), fonts = [o.font], f, c, list = candidates(o), width = o.maxX - o.minX;
    if (!o.fixed) for (f = o.font - 0.5; f >= min - 1e-9; f -= 0.5) fonts.push(Math.round(f * 100) / 100);
    var heightOf = function (font, angle, widest) {
      if (!angle) return o.font * 1.7;
      var a = angle * Math.PI / 180;
      return widest * Math.sin(a) + font * Math.cos(a) + o.font * 0.7;
    };
    for (c = 0; c < list.length; c++) {
      var cand = list[c], ind = cand.indices, labels = ind.map(o.label), best = null;
      if (!ind.length || (ind.length - 1) * min > width + o.font) continue;   // aucune orientation ne peut les loger
      for (var fi = 0; fi < fonts.length; fi++) {
        for (var ai = 0; ai < angles.length; ai++) {
          var font = fonts[fi], angle = angles[ai];
          var q = (angle === 0 && font >= Math.max(min, o.font - 1) ? 100 : 0) + font * 3 - angle / 30 * 1.1;
          if (best && q <= best.q) continue;
          var r = fits(o, ind, labels, font, angle, gap);
          if (!r) continue;
          var h = heightOf(font, angle, r.widest);
          if (h > o.maxHeight + 0.01) continue;
          best = { q: q, indices: ind, angle: angle, font: font, height: h, extraLeft: r.extra, unit: cand.unit, step: cand.step, grid: cand.grid || null, fit: true };
        }
      }
      if (best) return best;
    }
    // C1 : orientation ou taille choisies = jamais modifiées ; seule la densité s'adapte, avec plus de hauteur si le graphique le permet
    var angleVoulu = o.angle === 'auto' || o.angle === undefined ? null : o.angle, manuel = o.fixed || angleVoulu !== null;
    if (manuel && o.hardHeight > o.maxHeight) return layoutDates(Object.assign({}, o, { maxHeight: o.hardHeight, hardHeight: 0 }));
    var seul = o.ticks && o.ticks.mode === 'smart' && o.ticks.keepLast !== false ? o.days.length - 1 : 0;   // place insuffisante : un seul repère
    // rien de lisible : réglages demandés conservés, un seul repère, limitation signalée (fit: false), hauteur bornée à la place disponible
    var angleFin = angleVoulu || 0, fontFin = o.fixed ? o.font : min;
    var haut = manuel ? Math.min(heightOf(fontFin, angleFin, measure(o.label(seul), fontFin, o.family, o.bold)), o.maxHeight) : o.font * 1.7;
    return { indices: [seul], angle: angleFin, font: fontFin, height: haut, extraLeft: 0, unit: null, step: 0, grid: null, fit: false };
  }

  /* P12-30 (A1) : noms de catégories qui ne tiennent pas à l'horizontale → noms complets à 45° et saut régulier, mêmes valeurs écrites
     dans PowerPoint (qui ne sait pas abréger). Police automatique réduite jusqu'à minFont avant toute abréviation. null = ils tiennent
     (rendu horizontal inchangé). Parité : trame/axe_libelles.py › disposer_noms.
     o : labels, left, right (abscisses de la zone de tracé), minX, maxExtra, maxHeight, font, minFont (= font si taille choisie),
     family, bold. */
  function layoutNames(o) {
    var n = o.labels.length, f = o.font, k = Math.SQRT1_2;
    if (!n) return null;
    var every = Math.max(1, Math.ceil(n / Math.max(1, Math.floor((o.right - o.left) / (f * 3.6))))), band = (o.right - o.left) / n;
    var chars = Math.max(3, Math.floor(band * every / (f * 0.55)));
    if (o.labels.every(function (t) { return measure(t, f, o.family, o.bold) <= band * every * 0.95 && String(t).length <= chars; })) return null;
    var min = Math.min(o.minFont || f, f), size, res = null;
    for (size = f; ; size = Math.max(min, size - 0.5)) {
      res = inclinesAt(o, size);
      if (!res.cut || size <= min) return res;
    }
  }
  function inclinesAt(o, f) {
    var n = o.labels.length, k = Math.SQRT1_2, marge = 1.06;   // PowerPoint compose un peu plus large que la mesure
    var w = o.labels.map(function (t) { return measure(t, f, o.family, o.bold) * marge; });
    var maxLen = Math.max(f * 4, (o.maxHeight - f * (k + 0.7)) / k), extra = 0, step = 1, i, pass, band;
    for (pass = 0; pass < 2; pass++) {
      band = (o.right - o.left - extra) / n;
      step = Math.max(1, Math.ceil(f * 1.3 / Math.max(0.01, band * k)));
      var need = 0;
      for (i = 0; i < n; i += step) {   // la marge ajoutée réduit aussi la bande : résolution exacte
        var part = (i + 0.5) / n;
        need = Math.max(need, (Math.min(w[i], maxLen) * k + 2 - (o.left + (o.right - o.left) * part - o.minX)) / Math.max(0.1, 1 - part));
      }
      extra = Math.min(o.maxExtra, Math.max(0, need));
    }
    band = (o.right - o.left - extra) / n;
    var indices = [], texts = [], large = 0, cut = false;
    for (i = 0; i < n; i += step) {
      var t = String(o.labels[i]), lim = Math.min(maxLen, (o.left + extra + band * (i + 0.5) - o.minX - 2) / k);
      if (w[i] > lim + 0.01) {
        var c = Array.from(t);
        while (c.length > 1 && measure(c.join('').replace(/\s+$/, '') + '…', f, o.family, o.bold) * marge > lim) c.pop();
        t = c.join('').replace(/\s+$/, '') + '…'; cut = true;
      }
      indices.push(i); texts.push(t); large = Math.max(large, measure(t, f, o.family, o.bold) * marge);
    }
    return { angle: 45, font: f, step: step, indices: indices, texts: texts, cut: cut, extraLeft: extra, height: large * k + f * (k + 0.7) };
  }
  DM.workspace.axisX = Object.freeze({ dayNumber: dayNumber, shift: shift, formatDate: formatDate, formatCategory: formatCategory, windowOf: windowOf,
    selectTicks: selectTicks, layoutDates: layoutDates, layoutNames: layoutNames, layoutOptions: layoutOptions, measure: measure, monthEnd: monthEnd, parts: parts, DAY_MS: DAY_MS });
})(window.DeckMaker = window.DeckMaker || {});
