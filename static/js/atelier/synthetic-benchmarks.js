/* P12-35 : projections calendaires et matérialisation des séries internes. */
(function (DM) {
  'use strict';
  var U = DM.utils, TD = DM.tableData, dayMs = 86400000;

  function modelError(m) {
    if (!m || m.type !== 'annual-target' || !/^[a-z0-9-]{1,64}$/.test(m.id || '') ||
        typeof m.name !== 'string' || !m.name.trim() || Array.from(m.name).length > 80) return 'Modèle de benchmark invalide.';
    if (!Number.isFinite(m.rate) || ['linear', 'compound'].indexOf(m.method) < 0 ||
        m.rate < -100 || (m.method === 'compound' && m.rate === -100)) return 'Taux annuel hors domaine pour cette convention.';
    return null;
  }

  function anniversary(start, offset) {
    var year = start.getUTCFullYear() + offset, month = start.getUTCMonth();
    var last = new Date(0), target = new Date(0);
    last.setUTCFullYear(year, month + 1, 0);
    target.setUTCFullYear(year, month, Math.min(start.getUTCDate(), last.getUTCDate()));
    return target;
  }

  function years(from, to) {
    var a = new Date(from + 'T00:00:00Z'), b = new Date(to + 'T00:00:00Z');
    var n = b.getUTCFullYear() - a.getUTCFullYear();
    if (anniversary(a, n) > b) n--;
    var prev = anniversary(a, n);
    if (+b === +prev) return n;
    var next = anniversary(a, n + 1);
    return n + (b - prev) / (next - prev);
  }

  function performance(model, duration) {
    if (duration === 0) return 0;
    var rate = model.rate / 100;
    var value = model.method === 'linear' ? rate * duration : Math.expm1(duration * Math.log1p(rate));
    if (!Number.isFinite(value * 100) || value < -1) throw new Error('Projection hors domaine (performance inférieure à −100 % ou non finie).');
    return value;
  }

  function compatible(e) {
    return e && e.content && e.style && e.content.xKind === 'date' && ['line', 'area', 'column'].indexOf(e.content.chartType) !== -1 &&
      !e.content.benchmark && !e.tableLink && !e.style.stacking;
  }

  function sources(e) {
    return e.content.series.filter(function (s) { return !s.synthetic && s.cachedPoints && s.cachedPoints.length; });
  }

  function axisFor(e, s) {
    var st = e.style, ss = stOf(e, s);
    return ss.axis === 'secondary' ? st.axisY2 : st.axisY;
  }

  function isPercent(e, s) { var a = axisFor(e, s); return !!(a && a.format && a.format.kind === 'percent'); }

  function isCurve(e, s) { return ['line', 'area'].indexOf(stOf(e, s).chartType || e.content.chartType) >= 0; }

  /** Séries en % dont la nature (performance cumulée ou autre pourcentage) n'a pas été confirmée : jamais supposée. */
  function unconfirmed(e) {
    return sources(e).filter(function (s) { return isPercent(e, s) && ['cumulative', 'other'].indexOf(s.percentNature) < 0; });
  }

  function valueAt(s, day) {
    var p = s.cachedPoints.find(function (q) { return q.x === day && Number.isFinite(q.y); });
    return p ? p.y : null;
  }

  /** C1 : chaque série comparée doit avoir une base exploitable à l'origine commune. */
  function checkOrigin(e, origin) {
    sources(e).forEach(function (s) {
      var percent = isPercent(e, s), cumulative = percent && s.percentNature === 'cumulative', based = e.style.rebase === true && isCurve(e, s);
      if (based && percent && !cumulative) throw new Error('« ' + s.label + ' » : confirmez qu’il s’agit d’une performance cumulée avant de la comparer en base 100.');
      if (!based && !cumulative) return;
      var y = valueAt(s, origin), fraction = percent && axisFor(e, s).format.percentBasis === 'fraction';
      if (y === null || !((cumulative ? 1 + (fraction ? y : y / 100) : y) > 0)) {
        throw new Error('« ' + s.label + ' » : valeur inexploitable à l’origine commune du ' + TD.frDate(origin) + '.');
      }
    });
  }

  /** Axe du benchmark : principal en base 100 ou sur un axe en %, sinon axe secondaire en %. */
  function placeAxis(e, s) {
    var st = e.style, ss = st.seriesStyles[s.seriesKey], unit = st.axisY && st.axisY.format;
    if (st.rebase || (unit && unit.kind === 'percent')) {
      var moved = ss.axis === 'secondary';
      delete ss.axis;
      if (moved && st.rebase && !Object.keys(st.seriesStyles).some(function (k) { return st.seriesStyles[k].axis === 'secondary'; })) delete st.axisY2;
      return;
    }
    if (st.axisY2 && (!st.axisY2.format || st.axisY2.format.kind !== 'percent')) throw new Error('Aucun axe en pourcentage disponible.');
    st.axisY2 = st.axisY2 || { show: true, title: 'Performance cumulée', min: null, max: null,
      format: { kind: 'percent', percentBasis: 'fraction', decimals: 2, currency: null } };
    ss.axis = 'secondary';
  }

  function projectPoints(e, config, anchor, from) {
    var err = modelError(config);
    if (err) throw new Error(err);
    var period = TD.withAnchor(anchor || config.anchor || TD.parisToday(), function () {
      return TD.chartPeriod(config.rule, null, { ytdJan1: true });
    });
    if (period.error) throw new Error(period.error);
    var lo = period.start, hi = period.end, ax = e.style.axisX || {};
    if (from && from > lo) lo = from;
    if (typeof ax.min === 'string' && ax.min > lo) lo = ax.min;
    if (typeof ax.max === 'string' && ax.max < hi) hi = ax.max;
    var refs = sources(e), dates;
    if (e.content.series.some(function (s) {
      return !s.synthetic && !(s.cachedPoints || []).length && (e.bindings || []).some(function (b) {
        return b.bindingId === s.bindingId && b.seriesId;
      });
    })) throw new Error('Une série reliée n’a pas d’observations disponibles.');
    if (refs.length) {
      refs.forEach(function (s) {
        var set = new Set(s.cachedPoints.filter(function (p) {
          return typeof p.x === 'string' && p.x >= lo && p.x <= hi && TD.parseDay(p.x) && Number.isFinite(p.y);
        }).map(function (p) { return p.x; }));
        dates = dates ? dates.filter(function (d) { return set.has(d); }) : Array.from(set);
      });
      dates.sort();
    } else {
      dates = [];
      var first = Date.parse(lo + 'T00:00:00Z'), last = Date.parse(hi + 'T00:00:00Z');
      if ((last - first) / dayMs > 36600) throw new Error('Période synthétique supérieure à 100 ans.');
      for (var t = first; t <= last; t += dayMs) dates.push(new Date(t).toISOString().slice(0, 10));
    }
    if (dates.length < 2) throw new Error('La période doit contenir au moins deux dates communes.');
    var origin = dates[0], end = dates[dates.length - 1];
    // Contrôler aussi les extrêmes avant l’échantillonnage, dont la fin de période.
    performance(config, years(origin, end));
    var chosen = TD.samplePoints(dates.map(function (d) { return { date: d }; }), config.frequency);
    if (chosen[0].date !== origin) chosen.unshift({ date: origin });
    if (chosen.length > TD.POINTS_LIMIT) throw new Error('Choisissez une fréquence plus espacée : le graphique accepte au plus ' + TD.POINTS_LIMIT + ' observations synthétiques.');
    return chosen.map(function (p) { return { x: p.date, y: performance(config, years(origin, p.date)) }; });
  }

  function stOf(e, s) { return (e.style.seriesStyles || {})[s.seriesKey] || {}; }

  /** relocate : base 100 activée ou désactivée dans cette opération, l'axe du benchmark suit. */
  function materialize(e, anchor, relocate) {
    var synthetic = e.content.series.filter(function (s) { return s.synthetic; });
    if (!synthetic.length) return;
    if (!compatible(e)) throw new Error('Le benchmark exige un graphique daté non empilé et indépendant des tableaux.');
    if (relocate) synthetic.forEach(function (s) { placeAxis(e, s); });
    var plans = synthetic.map(function (s) {
      var axis = axisFor(e, s), format = axis && axis.format;
      var seriesStyle = stOf(e, s);
      if (e.style.rebase && ['line','area'].indexOf(seriesStyle.chartType || e.content.chartType) < 0) {
        throw new Error('La base 100 du benchmark exige une courbe ou une aire.');
      }
      var suffix = ' (synthétique)';
      if (!s.label || !s.label.endsWith(suffix)) s.label = (s.label || s.synthetic.name).slice(0, 100) + suffix;
      if (!e.style.rebase && (!format || format.kind !== 'percent')) throw new Error('Sélectionnez un axe de performance en pourcentage pour le benchmark.');
      var kind = e.style.rebase ? 'level' : format.percentBasis === 'fraction' ? 'fraction' : 'points';
      if (anchor) s.synthetic.anchor = anchor;
      return { s: s, kind: kind, pts: projectPoints(e, s.synthetic) };
    });
    // C1 : une seule origine par graphique, y compris entre plusieurs benchmarks de périodes différentes
    var origin = plans.reduce(function (o, p) { return p.pts[0].x > o ? p.pts[0].x : o; }, '');
    checkOrigin(e, origin);
    plans.forEach(function (plan) {
      var pts = plan.pts[0].x === origin ? plan.pts : projectPoints(e, plan.s.synthetic, null, origin);
      plan.s.cachedPoints = pts.map(function (p) {
        return { x: p.x, y: plan.kind === 'level' ? 100 * (1 + p.y) : plan.kind === 'fraction' ? p.y : p.y * 100 };
      });
    });
  }

  /** comparison : { natures: { seriesKey: cumulative | other }, base100 } = choix explicites de l'utilisateur (C1). */
  function configure(e, key, config, replace, addSeries, anchor, comparison) {
    if (e.locked || !compatible(e)) throw new Error('Ce graphique ne peut pas recevoir un benchmark à taux annuel.');
    var err = modelError(config);
    if (err) throw new Error(err);
    var next = U.clone(e), s = next.content.series.find(function (item) { return item.seriesKey === key; });
    var wasSynthetic = s && s.synthetic;
    if (!wasSynthetic && replace) {
      var binding = s && next.bindings.find(function (b) { return b.bindingId === s.bindingId; });
      if (!binding || binding.seriesId || next.content.series.length !== 1) throw new Error('Le remplacement est réservé à la seule série manuelle du graphique.');
      s.cachedPoints = [];
    } else if (!wasSynthetic) {
      var added = addSeries(next, { label: config.name });
      if (!added.ok) throw new Error(added.message);
      next = added.replace;
      s = next.content.series[next.content.series.length - 1];
    }
    s.synthetic = U.clone(config);
    s.label = config.name + ' (synthétique)';
    next.bindings.find(function (b) { return b.bindingId === s.bindingId; }).label = s.label;
    var st = next.style;
    st.seriesStyles = st.seriesStyles || {};
    var ss = st.seriesStyles[s.seriesKey] = st.seriesStyles[s.seriesKey] || {};
    ss.chartType = 'line';
    var natures = comparison && comparison.natures || {}, toBase100 = !!(comparison && comparison.base100) && st.rebase !== true;
    sources(next).forEach(function (r) {
      if (natures[r.seriesKey] === 'cumulative' || natures[r.seriesKey] === 'other') r.percentNature = natures[r.seriesKey];
    });
    if (toBase100) st.rebase = true;
    if (!wasSynthetic || toBase100) {
      var percent = { kind: 'percent', percentBasis: 'fraction', decimals: 2, currency: null };
      var unit = st.axisY && st.axisY.format;
      if (!sources(next).length && next.content.series.length === 1 && (!unit || unit.kind !== 'percent')) {
        st.axisY = Object.assign({}, st.axisY, {format: percent, min: null, max: null});
      } else next.content.series.forEach(function (x) { if (x.synthetic) placeAxis(next, x); });
    }
    s.synthetic.anchor = anchor || TD.parisToday();
    var open = unconfirmed(next)[0];
    if (open) {
      var day = projectPoints(next, s.synthetic)[0].x;
      throw new Error('« ' + open.label + ' » vaut ' + U.formatNumber(valueAt(open, day), Object.assign({}, axisFor(next, open).format, { decimals: 2 })) +
        ' à l’origine commune du ' + TD.frDate(day) + ' : indiquez s’il s’agit d’une performance cumulée.');
    }
    materialize(next);
    return next;
  }

  function rateText(m) {
    return String(m.rate).replace('.', ',') + ' % par an · ' + (m.method === 'compound' ? 'Capitalisée' : 'Linéaire simple');
  }

  DM.syntheticBenchmarks = { sources: sources, isPercent: isPercent, unconfirmed: unconfirmed, rateText: rateText, modelError: modelError, years: years, performance: performance, compatible: compatible,
    projectPoints: projectPoints, materialize: materialize, configure: configure };
})(window.DeckMaker);

