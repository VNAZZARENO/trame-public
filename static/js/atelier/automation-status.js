/* =============================================================================
   Trame — PHASE 6 (P6-21, P6-22) : STATUTS D'AUTOMATISATION (mode Repérage)
   -----------------------------------------------------------------------------
   VÉRIFICATEUR en lecture seule, pas un second moteur d'automatisation : il relit les séries du DataLoader
   (host.points, comme la sidebar Données) et évalue chaque automatisation avec les règles EXISTANTES
   (DM.tableData : requestedDate, resolve, seuils d'ancienneté TOLERANCE_DAYS / TRAME_TOLERANCES_OBSERVATION).
   Il ne modifie jamais le projet : valeurs brutes, liaisons, dates et historique restent intacts. Ses résultats
   vivent en mémoire uniquement (indicateurs d'interface, jamais enregistrés ni exportés).

   Statuts : ok (vert), warning (orange), error (rouge), pending (gris : lecture en cours), neutral (gris :
   non vérifiable — liaison sans règle de date, axe non daté, date du reporting absente). Aucun vert tant que la
   vérification n'est pas terminée. Agrégat (tableau, graphique) : gris tant qu'une lecture est en cours, puis
   rouge > orange > gris > vert.

   P9-09 : verifyAll(project) (toutes les slides) et overview(project, excelItems) (compteurs par liaison, par objet, par slide).
   Publie : DeckMaker.automationStatus = { create(opts) → engine, aggregate, LABELS, UI_ONLY_ATTR }
   opts : { points(seriesId, relire) → Promise<[{date, value}]>, series(seriesId) → fiche | null, onUpdate() }
   ========================================================================== */
(function (DM) {
  'use strict';

  var TD = DM.tableData;
  var RANK = { ok: 1, neutral: 2, warning: 3, error: 4 };
  var LABELS = { ok: 'Validé', warning: 'Avertissement', error: 'Erreur', pending: 'Vérification en cours', neutral: 'Non vérifiable' };
  var STALE = ' La valeur visible est la dernière valeur validée, pas une donnée fraîche.';
  var UI_ONLY_ATTR = 'data-dm-ui-only';   // marque de tout indicateur d'interface : à exclure de toute exportation

  function fr(v) { return TD.frDate(v); }
  function same(a, b) { return typeof a === 'number' && typeof b === 'number' && Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a), Math.abs(b)); }
  function num(v) { return typeof v === 'number' && isFinite(v) ? String(v) : '—'; }
  function mk(status, o) {
    var r = { status: status, requested: o.requested || null, observed: o.observed || null, message: o.message || '' };
    r.gapDays = typeof o.gapDays === 'number' ? o.gapDays : r.requested && r.observed && TD.parseDay(r.requested) && TD.parseDay(r.observed)
      ? Math.round((TD.parseDay(r.requested) - TD.parseDay(r.observed)) / 86400000) : null;
    if (o.availabilityOnly) r.availabilityOnly = true;
    return r;
  }

  function performanceBounds(t, rep, trace) {
    var resolve = DM.periodPerformance, spec = !trace && resolve && resolve.specOf({ dateRule: t.rule, performance: t.performance });
    var dates = trace || (spec && DM.dateSelection.bounds(spec, rep)) || {};
    return [
      { label: 'Début', date: dates.a, observation: dates.first },
      { label: 'Fin', date: dates.b, observation: dates.last }
    ].map(function (b) {
      return Object.assign({ label: b.label }, mk(null, {
        requested: b.date, observed: b.observation && b.observation.observed,
        gapDays: b.observation && b.observation.gapDays
      }));
    });
  }

  function classify(t, r) {
    if (r.status !== 'warning') return r;
    var freq = t.sourceFrequency, bounds = r.bounds || [r];
    // Les fréquences moins élevées gardent leurs propres règles d'ancienneté.
    // Les erreurs de calcul, de liaison et de valeur ne sont jamais reclassées.
    if (/^(daily|unknown|irregular)$/.test(freq || 'unknown') &&
        bounds.some(function (b) { return b.gapDays > 7; })) {
      r.status = 'error';
      r.message = 'Retard supérieur à une semaine. ' + r.message;
    } else if (r.availabilityOnly && freq === 'daily') {
      var expected = TD.parseDay(r.requested);
      if (expected && (expected.getUTCDay() === 0 || expected.getUTCDay() === 6)) {
        expected.setUTCDate(expected.getUTCDate() - (expected.getUTCDay() === 0 ? 2 : 1));
        if (r.observed === expected.toISOString().slice(0, 10)) {
          r.status = 'ok';
          r.message = 'Dernière observation vérifiée avant le week-end.';
        }
      }
    }
    return r;
  }

  function displayDetails(t, r, rep) {
    var bounds = r && r.bounds || (t.performance ? performanceBounds(t, rep) : [
      r && r.status !== 'pending' ? r : { requested: targetDate(t, rep) }
    ]);
    return {
      key: t.key, part: t.part, row: t.row, col: t.col, label: t.label || t.key, ticker: t.ticker, bounds: bounds,
      status: r ? r.status : 'neutral', message: r ? r.message : 'Non vérifié.'
    };
  }

  /* --- Cibles automatisées d'une slide (lecture seule du modèle) ----------------------------------------------- */
  function collect(project, slide) {
    var rep = TD.anchorToday(project.reportingDate), out = [];
    (slide.elements || []).forEach(function (e) {
      if (e && e.excelLink && typeof e.excelLink === 'object') return;   // P9-12 : un objet relié à Excel n'a qu'un statut (celui d'Excel)
      var byId = {};
      (e.bindings || []).forEach(function (b) { byId[b.bindingId] = b; });
      function add(t) {
        t.elementId = e.elementId;
        t.sig = JSON.stringify([t.kind, t.seriesId || null, t.rule || null, t.value === undefined ? null : t.value, t.observation || null, t.performance || null, t.formulaError||null, !!t.formulaSource, t.frequency || null, t.pointsSig || null, t.xKind || null, rep]);
        out.push(t);
      }
      if (e.kind === 'table' && e.content && Array.isArray(e.content.rows)) {
        e.content.rows.forEach(function (r, ri) {
          e.content.columns.forEach(function (c, ci) {
            var cell = r.cells[c.columnKey], b = cell && byId[cell.bindingId || cell.formula && cell.formula.sourceBindingId];
            if (!b || !b.seriesId) return;
            add({ key: e.elementId + '|cell|' + r.rowKey + '|' + c.columnKey, part: 'cell', row: r.rowKey, col: c.columnKey, kind: 'dl',
              seriesId: b.seriesId, rule: b.dateRule || null, formulaSource:!!(cell.formula&&cell.formula.sourceBindingId), formulaError:cell.formula&&cell.formula.error||null, value: cell.formula&&b.performance?b.performance.end.value/b.performance.start.value-1:cell.value, observation: b.observation || null, performance:b.performance||null, label: 'Cellule L' + (ri + 1) + 'C' + (ci + 1) });
          });
        });
      } else if (e.kind === 'text' && e.content && Array.isArray(e.content.paragraphs)) {
        var n = -1;
        e.content.paragraphs.forEach(function (p) {
          p.runs.forEach(function (run) {
            if (!run.field) return;
            n += 1;
            var f = run.field, b = f.bindingId ? byId[f.bindingId] : null, base = { key: e.elementId + '|field|' + n, part: 'field', index: n, label: 'Champ ' + (n + 1) };
            if (f.format && f.format.kind === 'date') add(Object.assign(base, { kind: 'date', rule: f.dateRule || null, value: f.value }));
            else if (b && b.seriesId) add(Object.assign(base, { kind: 'dl', seriesId: b.seriesId, rule: b.dateRule || null, value: f.value, observation: b.observation || null,performance:b.performance||null }));
          });
        });
      } else if (e.kind === 'chart' && e.content) {
        if (e.tableLink) {   // P12-12 : graphique relié à un tableau, état déjà calculé par la liaison (aucune lecture)
          var tl = e.tableLink.status || {};
          add({ key: e.elementId + '|table', part: 'series', kind: 'tablelink', label: e.name || 'Graphique relié',
            value: [tl.state || 'ok', tl.error || (tl.warnings || []).join(' ')] });
        }
        if (e.content.benchmark && DM.benchmark) {   // P11-36 : une cible par série DataLoader du benchmark (composants, comparaison, change)
          var bm = e.content.benchmark, rel = DM.benchmark.isRelative(bm);
          DM.benchmark.requiredSeries(bm).forEach(function (sid) {
            add({ key: e.elementId + '|bm|' + sid, part: 'series', kind: 'bmseries', seriesId: sid, label: (bm.name || 'Benchmark') + ' · ' + String(sid).split('|')[1],
              bm: { calc: bm.calc || null, relative: rel, end: bm.period && bm.period.end || null }, pointsSig: JSON.stringify([bm.calc || null, bm.period]) });
          });
        }
        (e.content.series || []).forEach(function (s) {
          var b = byId[s.bindingId];
          if (!b || !b.seriesId) return;
          var pts = Array.isArray(s.cachedPoints) ? s.cachedPoints : [];
          add({ key: e.elementId + '|series|' + s.seriesKey, part: 'series', kind: 'series', seriesId: b.seriesId, label: s.label || b.label || s.seriesKey,
            xKind: e.content.xKind, points: pts, pointsSig: JSON.stringify(pts), rule: b.dateRule || null, frequency: b.frequency || null });   // P9-07 : période enregistrée
        });
        (e.content.slices || []).forEach(function (p) {
          var b = byId[p.bindingId];
          if (!b || !b.seriesId) return;
          add({ key: e.elementId + '|slice|' + p.sliceKey, part: 'slice', kind: 'slice', seriesId: b.seriesId, value: p.value, label: p.label || p.sliceKey, rule: b.dateRule || null, observation: b.observation || null });
        });
      }
    });
    return out;
  }


  /* --- P9-09 : synthèse de tout le projet (pure, sans lecture) ------------------------------------------------- */
  function emptyCounts() { return { ok: 0, warning: 0, error: 0, neutral: 0, pending: 0 }; }
  function addTo(c, status) { c[Object.prototype.hasOwnProperty.call(c, status) ? status : 'neutral'] += 1; }
  function sumCounts(a, b) { Object.keys(a).forEach(function (k) { a[k] += b[k]; }); return a; }
  /** Une ligne par LIAISON : Trame = une cible (cellule, champ, série, part), Excel = un objet. Aucun statut n'est forcé
      au vert : une cible sans résultat valable (signature ou génération différentes) est « non vérifiée » (gris).
      Total général = somme des slides = somme des objets = somme des liaisons. */
  function overview(project, excelItems, resultOf, collector) {
    var rep = TD.anchorToday(project.reportingDate), excel = {};
    (excelItems || []).forEach(function (x) { (excel[x.elementId] = excel[x.elementId] || []).push(x); });
    var total = emptyCounts(), slides = (project.slides || []).map(function (s, i) {
      var counts = emptyCounts(), objects = [], byEl = {};
      collector(project, s).forEach(function (t) { (byEl[t.elementId] = byEl[t.elementId] || []).push(t); });
      (s.elements || []).forEach(function (e) {
        var items = [], source;
        if (excel[e.elementId]) {
          source = 'excel';
          excel[e.elementId].forEach(function (x) { items.push({
            key: x.automationId || e.elementId, label: x.name || e.name || e.elementId, status: x.status, message: x.message || '',
            excel: { file: x.file, sheet: x.sheet, checkedAt: x.checkedAt, lastRefreshAt: x.lastRefreshAt }
          }); });
        } else if (byEl[e.elementId]) {
          source = 'trame';
          byEl[e.elementId].forEach(function (t) {
            items.push(displayDetails(t, resultOf(t), rep));
          });
        }
        if (!items.length) return;
        var c = emptyCounts();
        items.forEach(function (it) { addTo(c, it.status); });
        sumCounts(counts, c);
        objects.push({ elementId: e.elementId, kind: e.kind, name: e.name || e.elementId, source: source, counts: c, items: items });
      });
      sumCounts(total, counts);
      return { slideId: s.slideId, index: i, counts: counts, objects: objects };
    });
    return { total: total, slides: slides, busy: total.pending > 0 };
  }

  /* --- Évaluations (règles existantes, aucun seuil nouveau) -------------------------------------------------- */
  function evalDate(t, rep) {
    if (!t.rule) return mk('neutral', { message: 'Champ date sans règle : impossible de déterminer la date attendue.' });
    if (!rep && needsReporting(t.rule)) return noReporting(t.rule, 'ce champ date');   // décision 2
    var q = TD.requestedDate(t.rule, rep);
    if (q.error) return mk('error', { observed: t.value, message: q.error });
    // décision 1 : date affichée qui ne correspond plus à la règle = donnée périmée (rouge) ; le texte n'est pas modifié
    if (t.value !== q.date) return mk('error', { requested: q.date, observed: t.value, message: 'Date affichée (' + fr(t.value) + ') plus à jour : la règle donne ' + fr(q.date) + '. La vérification ne modifie pas le texte ; revalidez le champ dans Données.' });
    return mk('ok', { requested: q.date, observed: q.date, gapDays: 0, message: 'Champ date dynamique conforme à la référence configurée.' });
  }
  /** Règle qui dépend de la date du reporting (pas de date précise ni de référence propre). */
  function needsReporting(rule) { return !!rule && rule.kind !== 'fixed'; }   // V154 (D2) : une ancienne `reference` manuelle est inerte (PIT automatique)
  function noReporting(rule, what) {
    return mk('neutral', { message: 'Date de référence non définie : indispensable pour vérifier ' + what + ' (règle « ' + TD.describe(rule) + ' »). Aucun résultat n\'est calculé à une date arbitraire.' });
  }
  function evalValue(t, pts, freq, rep, rule) {
    if (!rep && needsReporting(rule)) return noReporting(rule, t.kind === 'slice' ? 'cette part' : 'cette liaison');   // décisions 2 et 5
    var res = TD.resolve(rule, pts, { reportingDate: rep, frequency: freq });
    var req = TD.requestedDate(rule, rep).date || null;
    if (res.error) return mk('error', { requested: req, observed: res.code === 'stale' ? res.lastAvailable : null, message: res.error + STALE });
    if (typeof t.value !== 'number' || !isFinite(t.value)) return mk('error', { requested: res.requested, message: 'Valeur absente : aucune donnée fiable n\'est affichée.' });
    if (!same(t.value, res.value)) {   // décision 1 : donnée périmée = rouge ; la vérification reste en lecture seule
      return mk('error', { requested: res.requested, observed: res.observed, message: 'Valeur affichée (' + num(t.value) + ') plus à jour : la donnée actuelle vérifiée du DataLoader est ' +
        num(res.value) + ' au ' + fr(res.observed) + '. La vérification ne modifie pas la valeur ; actualisez les données liées.' });
    }
    var o = t.observation;
    if (o && (o.requested !== res.requested || o.observed !== res.observed)) {   // valeur exacte, seules les dates enregistrées ont vieilli
      return mk('warning', { requested: res.requested, observed: res.observed, message: 'Valeur conforme à la donnée actuelle, mais dates enregistrées (demandée ' + fr(o.requested) +
        ', observée ' + fr(o.observed) + ') différentes du calcul actuel : actualisez les données liées.' });
    }
    if (res.observed !== res.requested || res.warning) {
      return mk('warning', { requested: res.requested, observed: res.observed, gapDays: res.gapDays, availabilityOnly: true,
        message: 'Valeur insérée automatiquement, mais observation disponible à une date antérieure' + (res.warning ? ' (' + res.warning + ')' : '') + '.' });
    }
    return mk('ok', { requested: res.requested, observed: res.observed, gapDays: 0, message: 'Donnée conforme : observée à la date demandée.' });
  }
  /* Décisions 4 et 6 : seul le DERNIER point pertinent (le plus récent, au plus tard à la date du reporting) est vérifié,
     pas chaque observation historique. Point futur : rouge. Retard dans le seuil d'ancienneté existant de la série
     (TD.tolerance) : orange ; au-delà, donnée absente ou lecture impossible : rouge ; conforme : vert. */
  function evalSeries(t, pts, freq, rep) {
    if (t.xKind !== 'date') return mk('neutral', { message: 'Axe non daté : impossible de rattacher les points de cette série à une date à vérifier.' });
    // D1 (clôture P9-07) : mêmes contraintes que la page Dates (TD.chartPeriod) avant toute vérification. Fin fixe postérieure au
    // reporting, début postérieur à la fin ou règle invalide = erreur, jamais vert ; fin fixe valide = vérifiée à SA date ; période
    // dynamique = date du reporting ; sans date du reporting, une période dynamique reste non vérifiable (comportement validé).
    var fin = 'aujourd’hui (Paris)';   // P10-26 (D2)
    if (t.rule && (rep || typeof t.rule.reference === 'string')) {
      var per = TD.chartPeriod(t.rule, rep, { ytdJan1: !!t.frequency });   // P10-25 : YTD au 1er janvier pour une période enregistrée avec fréquence
      if (per.error) return mk('error', { requested: rep || null, message: 'Période de la série invalide : ' + per.error + ' Aucune donnée n’est validée.' });
      if (per.end !== rep) fin = 'la fin de la période';
      rep = per.end;
    }
    if (!rep) return mk('neutral', { message: 'Date de référence non définie : indispensable pour vérifier cette série. Aucun résultat n\'est calculé à une date arbitraire.' });
    var cached = t.points.filter(function (p) { return p && typeof p.x === 'string' && TD.parseDay(p.x.slice(0, 10)); })
      .map(function (p) { return { date: p.x.slice(0, 10), value: p.y }; }).sort(function (a, b) { return a.date < b.date ? -1 : 1; });
    var future = cached.filter(function (p) { return p.date > rep; });
    if (future.length) return mk('error', { requested: rep, observed: future[future.length - 1].date, message: 'Point du graphique postérieur à ' + fin + ' (' + fr(future[future.length - 1].date) + ') : donnée future interdite.' });
    var res = TD.resolve({ kind: 'fixed', date: rep }, pts, { frequency: freq });   // D2 : vérification À la date de fin (fixe ou Paris), jamais réancrée
    if (res.error) return mk('error', { requested: rep, observed: res.code === 'stale' ? res.lastAvailable : null, message: res.error + STALE });
    var last = cached[cached.length - 1];
    if (!last) return mk('error', { requested: rep, message: 'Aucun point dans le graphique pour cette série reliée.' });
    var raw = TD.normalizePoints(pts).filter(function (p) { return p.date === last.date; })[0];
    if (!raw) return mk('error', { requested: rep, observed: last.date, message: 'Dernier point absent de l’historique DataLoader : actualisez la série.' });
    if (!same(raw.value, last.value)) {   // décision 1 : point affiché périmé
      return mk('error', { requested: rep, observed: last.date, message: 'Dernier point (' + num(last.value) + ') plus à jour : la donnée actuelle vérifiée du DataLoader au ' + fr(last.date) + ' est ' + num(raw.value) + '. La vérification ne modifie pas la série ; actualisez-la.' });
    }
    var gap = Math.round((TD.parseDay(rep) - TD.parseDay(last.date)) / 86400000), max = TD.tolerance(freq);
    if (last.date < res.observed) {   // décision 6 : série en retard sur la donnée disponible
      return gap > max
        ? mk('error', { requested: rep, observed: last.date, gapDays: gap, message: 'Série en retard hors tolérance : dernier point au ' + fr(last.date) + ' (' + gap + ' j avant la date de vérification, seuil ' + max + ' j), donnée disponible au ' + fr(res.observed) + '.' })
        : mk('warning', { requested: rep, observed: last.date, gapDays: gap, message: 'Série en retard dans la tolérance : dernier point au ' + fr(last.date) + ', donnée disponible au ' + fr(res.observed) + ' (seuil ' + max + ' j).' });
    }
    if (last.date !== rep) return mk('warning', { requested: rep, observed: last.date, gapDays: gap, availabilityOnly: true, message: 'Dernier point antérieur à la date de vérification (' + fr(rep) + '), dans la tolérance (seuil ' + max + ' j).' });
    return mk('ok', { requested: rep, observed: last.date, gapDays: 0, message: 'Série à jour à la date de vérification (' + fr(rep) + ').' });
  }
  /* P11-36 : série d'un benchmark synthétique. Vert seulement si le calcul enregistré est celui de la date de référence (période variable), repose
     sur la DERNIÈRE observation disponible, inchangée dans le DataLoader, et n'est pas partiel. Période fixe : vérifiée à SA fin, jamais réancrée ;
     une lecture en échec reste rouge (readError) : une période fixe ne masque aucune erreur de récupération. */
  function evalBenchmarkSeries(t, pts, freq, rep) {
    var bm = t.bm, calc = bm.calc;
    if (!calc) return mk('error', { message: 'Benchmark jamais calculé : aucune valeur validée. Utilisez « Recalculer le benchmark » (panneau Données).' });
    var day = bm.relative ? rep : bm.end;
    if (!day) return mk('neutral', { message: 'Date de référence non définie : aucun résultat n\'est calculé à une date arbitraire.' });
    if (bm.relative && calc.pit !== day) return mk('error', { requested: day, observed: calc.pit, message: 'Benchmark périmé : calculé à la date de référence du ' + fr(calc.pit) + ', aujourd’hui (Paris) ' + fr(day) + '. Recalculez le benchmark.' + STALE });
    var res = TD.resolve({ kind: 'fixed', date: day }, pts, { frequency: freq });
    if (res.error) return mk('error', { requested: day, observed: res.code === 'stale' ? res.lastAvailable : null, message: res.error + STALE });
    var rec = (calc.components || []).concat(calc.others || []).filter(function (x) { return x.seriesId === t.seriesId; })[0];
    if (!rec) return mk('error', { requested: day, message: 'Série absente de la dernière trace de calcul : recalculez le benchmark.' });
    if (rec.fp) {   // V158 (D4) : empreinte de TOUTES les observations utilisées (base as-of à dernière ≤ fin) : révision, ajout ou suppression intermédiaire
      var now = DM.benchmark.fingerprint(pts, rec.from, rec.to);
      if (now.n !== rec.n || now.fp !== rec.fp) {
        return mk('error', { requested: day, observed: rec.lastObs, message: 'Historique ' + (now.n > rec.n ? 'complété (' + (now.n - rec.n) + ' observation(s) ajoutée(s))' : now.n < rec.n ? 'amputé (' + (rec.n - now.n) + ' observation(s) supprimée(s))' : 'révisé (au moins une observation modifiée)') +
          ' dans le DataLoader entre le ' + fr(rec.from) + ' et le ' + fr(rec.to) + ' : recalculez le benchmark.' + STALE });
      }
    }
    var raw = TD.normalizePoints(pts).filter(function (p) { return p.date === rec.lastObs; })[0];
    if (!raw || !same(raw.value, rec.lastValue)) return mk('error', { requested: day, observed: rec.lastObs, message: 'Niveau du ' + fr(rec.lastObs) + ' ' + (raw ? 'modifié dans le DataLoader (' + num(rec.lastValue) + ' enregistré, ' + num(raw.value) + ' actuel)' : 'absent du DataLoader') + ' : recalculez le benchmark.' + STALE });
    if (rec.lastObs < res.observed) return mk('error', { requested: day, observed: rec.lastObs, message: 'Nouvelle observation disponible au ' + fr(res.observed) + ' (benchmark calculé jusqu’au ' + fr(rec.lastObs) + ') : recalculez le benchmark.' + STALE });
    if (!rec.fp) return mk('warning', { requested: day, observed: rec.lastObs, message: 'Calcul ancien : valeurs conservées ; recalculez le benchmark pour vérifier les historiques.' });
    if (calc.state !== 'ok') return mk('warning', { requested: day, observed: rec.lastObs, message: 'Benchmark enregistré comme partiel (' + ((calc.warnings || [])[0] || 'séries incomplètes ou anciennes') + ') : jamais certifié à jour.' });
    return mk('ok', { requested: day, observed: rec.lastObs, message: 'Série du benchmark à jour (dernière observation ' + fr(rec.lastObs) + ').' });
  }
  function evaluate(t, pts, freq, rep) {
    if(t.formulaError)return mk('error',{message:'Formule en erreur : '+t.formulaError});
    if(t.performance){
      if(!DM.periodPerformance)return mk('neutral',{message:'Contrat performance non disponible.'});
      var trace = {}, r = DM.periodPerformance.resolve({dateRule:t.rule,performance:t.performance},pts,rep,null,trace);
      var bounds = performanceBounds(t, rep, trace.evaluation);
      var opts = { requested: bounds[1].requested, observed: bounds[1].observed };
      var result;
      if (r.error) result = mk('error', Object.assign(opts, { message: (trace.evaluation ? trace.evaluation.errors.join(' ') : r.error) + STALE }));
      else if (!same(t.value, r.fraction)) result = mk('error', Object.assign(opts, { message: 'Performance périmée : les niveaux relus donnent une autre variation.' + STALE }));
      else if (['start','end'].some(function(k) {
        var a = r.performance[k], b = t.performance[k];
        return !b || a.requested !== b.requested || a.observed !== b.observed || !same(a.value, b.value);
      })) result = mk('warning', Object.assign(opts, { message: 'Variation conforme, mais provenance des deux bornes à actualiser.' }));
      else {
        var source = t.performance.source || {}, uncertain = !source.currency || source.currency === 'UNKNOWN' || !source.distributions || source.distributions === 'unknown';
        var delayed = bounds.some(function (b) { return b.gapDays > 0; });
        result = mk(uncertain || delayed ? 'warning' : 'ok', Object.assign(opts, {
          message: 'Variation de niveau et deux observations vérifiées.' + (uncertain ? ' Devise ou distributions non qualifiées : aucune certification financière.' : '')
        }));
      }
      result.bounds = bounds;
      return result;
    }
    if (t.kind === 'bmseries') return evalBenchmarkSeries(t, pts, freq, rep);   // P11-36
    if (t.kind === 'series') return evalSeries(t, pts, freq, rep);
    // décision 5 : part reliée vérifiée à la date du reporting (convention de VÉRIFICATION ; valeur, source et liaison inchangées)
    if (t.kind === 'slice') return evalValue(t, pts, freq, rep, t.rule || { kind: 'report' });   // P9-07 : règle de la part si définie
    if (!t.rule) return mk('neutral', { message: 'Liaison antérieure sans règle de date : impossible de déterminer la date à vérifier. Choisissez une règle dans Données.' });
    return evalValue(t, pts, freq, rep, t.rule);
  }

  function targetDate(t, rep) {
    if (t.kind === 'series') {
      if (!t.rule) return rep;
      return TD.chartPeriod(t.rule, rep, { ytdJan1: !!t.frequency }).end || null;
    }
    if (t.kind === 'bmseries') return t.bm.relative ? rep : t.bm.end;
    var rule = t.rule || (t.kind === 'slice' ? { kind: 'report' } : null);
    return rule ? TD.requestedDate(rule, rep).date || null : null;
  }

  /** Lecture DataLoader en échec : rouge, avec la date demandée quand elle est calculable et un motif lisible. */
  function readError(t, rep, err) {
    var detail = String((err && err.message) || '').replace(/^\s*DataLoader\s*:?\s*/i, '').replace(/[\s:.]+$/, '');
    var req = targetDate(t, rep);
    return mk('error', { requested: req, message: 'Échec de lecture DataLoader' + (detail ? ' (' + detail + ')' : '') + '.' + STALE });
  }
  /** Statut global d'un ensemble : gris tant qu'une lecture est en cours, puis rouge > orange > gris > vert. */
  function aggregate(list) {
    if (!list.length) return null;
    if (list.some(function (r) { return r.status === 'pending'; })) return 'pending';
    return list.reduce(function (best, r) { return RANK[r.status] > RANK[best] ? r.status : best; }, 'ok');
  }

  /* Concurrence (correctif P6-21/P6-22) : une réponse du DataLoader ne peut écrire un statut que si elle est la DERNIÈRE
     lecture demandée pour cette cible ET qu'elle appartient à la génération courante. Chaque synchronisation qui a besoin
     d'une source lance sa propre lecture fraîche (jeton `req`) ; reset() (Repérage ON ou OFF) ouvre une nouvelle
     génération. Une lecture ancienne qui termine réellement après une plus récente (succès ou échec) est ignorée : elle
     ne modifie ni statut, ni valeur, ni liaison (le vérificateur n'écrit jamais dans le projet). */
  function create(opts) {
    var o = opts || {}, results = {}, targets = [], byElement = {}, notify = null, generation = 0, seq = 0;
    var maxAge = o.maxAge || 10 * 60 * 1000, expiryTimer = null, lastCheckedAt = null, recheckRequested = false;
    function usable(t) {
      var r = results[t.key], age = r && Date.now() - r.checkedAt;
      return r && r.sig === t.sig && r.gen === generation && (r.status === 'pending' || (age >= 0 && age < maxAge)) ? r : null;
    }
    function schedule(recheck) {
      if (recheck) recheckRequested = true;
      if (notify) return;
      notify = setTimeout(function () {
        var requested = recheckRequested;
        notify = null;
        recheckRequested = false;
        if (typeof o.onUpdate === 'function') o.onUpdate(requested);
      }, 0);
    }
    function scheduleExpiry(delay) {
      if (expiryTimer || typeof o.onUpdate !== 'function') return;
      expiryTimer = setTimeout(function () {
        expiryTimer = null;
        var now = Date.now(), next = Infinity, expired = false;
        Object.keys(results).forEach(function (key) {
          var r = results[key];
          if (r.status === 'pending') return;
          var remaining = r.checkedAt + maxAge - now;
          if (remaining <= 0 || r.checkedAt > now) {
            delete results[key];
            expired = true;
          } else next = Math.min(next, remaining);
        });
        if (expired) schedule(true);
        if (Number.isFinite(next)) scheduleExpiry(next);
      }, delay);
    }
    /** Signature effective d'une cible : signature du modèle + fréquence d'observation de sa source (métadonnée externe qui
        entre dans les règles d'ancienneté). Posée sur chaque cible collectée par ce moteur. */
    function stamp(list) {
      list.forEach(function (t) {
        if (!t.seriesId) return;
        var info = typeof o.series === 'function' ? o.series(t.seriesId) : null;
        t.sourceFrequency = info && info.metadata && info.metadata.observationFrequency;
        t.ticker = info && info.ticker || String(t.seriesId).split('|')[1] || t.seriesId;
        t.sig += '|f:' + (t.sourceFrequency || '');
      });
      return list;
    }
    function collectAll(project) {
      var out = [];
      (project.slides || []).forEach(function (s) { out = out.concat(stamp(collect(project, s))); });
      return out;
    }

    /* Lectures (niveau moteur) : une lecture en vol ou en file par source, ancre PIT et génération, partagée par toutes les cibles
       (slide affichée et contrôle global) ; au plus `maxReads` lectures simultanées, tous appelants confondus ; une lecture
       en file dont plus aucune cible n'attend (génération périmée, cible modifiée ou retirée) n'est jamais lancée. Une
       lecture TERMINÉE n'est jamais réutilisée par une demande fraîche. */
    var reads = {}, queue = [], running = 0, maxReads = 4;
    function pendingResult(t, id) {
      return { seriesId: t.seriesId, sig: t.sig, gen: generation, req: id, status: 'pending', message: 'Vérification en cours : lecture du DataLoader…', requested: null, observed: null, gapDays: null };
    }
    function enqueue(sid, ts, urgent) {
      var key = JSON.stringify([sid, ts[0].rep]);
      var e = reads[key];
      if (e && e.gen === generation) {   // lecture compatible (même génération) en file ou en vol : on la rejoint
        ts.forEach(function (t) { e.ts.push(t); results[t.key] = pendingResult(t, e.id); });
        if (urgent && e.state === 'queued' && queue.indexOf(e) > 0) { queue.splice(queue.indexOf(e), 1); queue.unshift(e); }
        return;
      }
      e = { id: ++seq, key: key, sid: sid, gen: generation, ts: ts.slice(), state: 'queued' };
      reads[key] = e;
      ts.forEach(function (t) { results[t.key] = pendingResult(t, e.id); });
      if (urgent) queue.unshift(e); else queue.push(e);
    }
    function finish(e, pts, err) {
      running -= 1;
      if (reads[e.key] === e) delete reads[e.key];
      done(e, pts, err);
      pump();
    }
    function pump() {
      while (running < maxReads && queue.length) {
        var e = queue.shift();
        var live = e.gen === generation && e.ts.some(function (t) { var r = results[t.key]; return r && r.req === e.id && r.sig === t.sig && r.gen === e.gen; });
        if (!live) { if (reads[e.key] === e) delete reads[e.key]; continue; }
        e.state = 'running'; running += 1;
        (function (x) {
          Promise.resolve().then(function () { return o.points(x.sid, true); })
            .then(function (pts) { finish(x, pts, null); }, function (err) { finish(x, null, err); });
        })(e);
      }
    }
    function remember(t, result, req) {
      lastCheckedAt = Date.now();
      results[t.key] = Object.assign(classify(t, result), {
        seriesId: t.seriesId, sig: t.sig, gen: generation, req: req, checkedAt: lastCheckedAt
      });
      scheduleExpiry(maxAge);
    }
    function plan(t, rep, need, mode) {
      var cur = usable(t);
      t.rep = rep;
      if (cur && (cur.status === 'pending' || (mode !== 'force' && !(mode === 'retry' && cur.readFailed)))) return;
      if (t.kind === 'date') { remember(t, evalDate(t, rep), 0); return; }
      if (t.kind === 'tablelink') {
        var st = t.value[0], status = st === 'error' || st === 'broken' ? 'error' : st === 'warning' ? 'warning' : 'ok';
        remember(t, mk(status, { message: t.value[1] || 'Graphique à jour avec son tableau.' }), 0); return;
      }
      if (t.formulaSource) {
        var cached = t.performance;
        var pts = cached ? [cached.start, cached.end].filter(Boolean).map(function (b) { return { date: b.observed, value: b.value }; }) : [];
        var checked = evaluate(t, pts, t.sourceFrequency, rep);
        if (checked.status !== 'error') {
          checked.status = 'warning';
          checked.message = 'Instantané enregistré, non relu depuis DataLoader. Actualisez explicitement dans Données. ' + checked.message;
        }
        remember(t, checked, 0);
        return;
      }
      (need[t.seriesId] = need[t.seriesId] || []).push(t);
    }
    function launch(need, urgent) {
      Object.keys(need).forEach(function (sid) { enqueue(sid, need[sid], urgent); });
      pump();
    }
    /** Met à jour les cibles de la slide ; lit les séries dont une cible est nouvelle ou modifiée (prioritaire sur le contrôle global). */
    function sync(project, slide) {
      var rep = TD.anchorToday(project.reportingDate), need = {};
      targets = stamp(collect(project, slide));
      byElement = {};
      targets.forEach(function (t) {
        (byElement[t.elementId] = byElement[t.elementId] || []).push(t);
        plan(t, rep, need);
      });
      launch(need, true);
      return targets;
    }
    /** Même cache que Repérage. La réouverture permet de retenter les lectures en échec. */
    function verifyAll(project, limit, mode) {
      var rep = TD.anchorToday(project.reportingDate), need = {}, all = collectAll(project), keep = {};
      if (typeof limit === 'number' && limit > 0) maxReads = limit;
      all.forEach(function (t) { keep[t.key] = true; });
      Object.keys(results).forEach(function (k) { if (!keep[k]) delete results[k]; });
      all.forEach(function (t) { plan(t, rep, need, mode); });
      launch(need, false);
      if (mode === 'force' && Object.keys(need).length) schedule();
    }
    function done(e, pts, err) {
      if (e.gen !== generation) return;   // génération périmée (Repérage relancé ou désactivé) : réponse ignorée
      var changed = false;
      e.ts.forEach(function (t) {
        var cur = results[t.key];
        // seule la dernière lecture demandée pour cette cible peut écrire son statut (même signature, même jeton)
        if (!cur || cur.req !== e.id || cur.sig !== t.sig || cur.gen !== e.gen || cur.status !== 'pending') return;
        var failure = err || (!Array.isArray(pts) && new Error('Historique invalide'));
        var checked = failure ? readError(t, t.rep, failure) : evaluate(t, pts, t.sourceFrequency, t.rep);
        if (failure) checked.readFailed = true;
        remember(t, checked, e.id);
        changed = true;
      });
      if (changed) schedule();
    }
    function entry(t) {
      var r = usable(t);
      return Object.assign({ key: t.key, label: t.label, part: t.part, kind: t.kind, seriesId: t.seriesId || null, row: t.row, col: t.col, index: t.index }, r || { status: 'pending' });
    }
    return {
      sync: sync,
      verifyAll: verifyAll,
      overview: function (project, excelItems) {
        var report = overview(project, excelItems, usable, function (pr, sl) { return stamp(collect(pr, sl)); });
        report.lastCheckedAt = lastCheckedAt;
        return report;
      },
      invalidateSource: function (id) {
        Object.keys(reads).forEach(function (k) { if (reads[k].sid === id) delete reads[k]; });
        Object.keys(results).forEach(function (k) { if (results[k].seriesId === id) delete results[k]; });
      },
      reset: function () {
        generation += 1;
        results = {}; reads = {}; queue = [];
        clearTimeout(expiryTimer); expiryTimer = null;
      },
      generation: function () { return generation; },
      targetsOf: function (elementId) { return (byElement[elementId] || []).map(entry); },
      statusOf: function (key) { var t = targets.filter(function (x) { return x.key === key; })[0]; return t ? entry(t) : null; },
      summaryOf: function (elementId) {
        var list = (byElement[elementId] || []).map(entry);
        return list.length ? { status: aggregate(list), items: list } : null;
      },
      /** P6-24 (E6) : par slide, statuts DÉJÀ vérifiés et encore valables (même signature, génération courante) ;
          rien n'est lu ni relancé : une cible jamais vérifiée reste « non vérifiée ». */
      audit: function (project) {
        return (project.slides || []).map(function (s) {
          var ts = stamp(collect(project, s)), n = { slideId: s.slideId, total: ts.length, verified: 0, error: 0 };
          ts.forEach(function (t) {
            var r = usable(t);
            if (r && r.status !== 'pending' && !r.readFailed) { n.verified += 1; if (r.status === 'error') n.error += 1; }
          });
          return n;
        });
      }
    };
  }

  DM.automationStatus = Object.freeze({ create: create, aggregate: aggregate, collect: collect, LABELS: LABELS, UI_ONLY_ATTR: UI_ONLY_ATTR });
})(window.DeckMaker = window.DeckMaker || {});
