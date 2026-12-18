/* P12-08 : orchestration du mode Niveau / Performances. Aucun calcul financier ici.
   Les valeurs viennent de DM.dateSelection.evaluate et les liaisons de DM.periodPerformance / applyTableAutomation.
   Convention native : performance relative = fin / début − 1. Variation absolue et points de base : refus, sans contournement. */
(function (DM) {
  'use strict';
  function DS() { return DM.dateSelection; }
  function TD() { return DM.tableData; }
  function PP() { return DM.periodPerformance; }

  function sourceDe(info) {
    var md = info && info.metadata || {}, field = String(info && info.field || '').toLowerCase(), cur = md.currency || '';
    return { kind: field === 'nav' || field === 'vl' ? 'nav_level' : 'price_level',
      currency: /^[A-Z]{3}$/.test(cur) ? cur : 'UNKNOWN', distributions: 'unknown', sameSeries: true };
  }

  function refuserConvention(mode, convention) {
    if (convention === 'absolue' || convention === 'points-de-base') return 'Le moteur natif calcule une performance relative (fin / début − 1). Une variation absolue ou en points de base n’est pas appliquée : aucune formule, aucune colonne masquée.';
    if (mode === 'niveau' && convention && convention !== 'niveau') return 'Le mode Niveau affiche le niveau brut. Aucune autre convention n’est appliquée.';
    if (mode === 'performances' && convention !== 'relative') return 'Le mode Performances exige la convention relative (fin / début − 1).';
    if (mode !== 'niveau' && mode !== 'performances') return 'Mode inconnu.';
    return null;
  }

  function couvertes(el) {
    var rows = el.content.rows || [], cols = el.content.columns || [], ri = {}, ci = {}, cov = {};
    rows.forEach(function (r, i) { ri[r.rowKey] = i; });
    cols.forEach(function (c, i) { ci[c.columnKey] = i; });
    (el.content.merges || []).forEach(function (m) {
      var r0 = ri[m.rowKey], c0 = ci[m.columnKey];
      if (r0 === undefined || c0 === undefined) return;
      for (var r = r0; r < r0 + (m.rowSpan || 1); r++) for (var c = c0; c < c0 + (m.colSpan || 1); c++) {
        if (r !== r0 || c !== c0) cov[rows[r].rowKey + '|' + cols[c].columnKey] = true;
      }
    });
    return cov;
  }

  function cellulesDe(el, refs) {
    var cov = couvertes(el), out = [];
    (refs || []).forEach(function (ref) {
      var row = (el.content.rows || []).filter(function (r) { return r.rowKey === ref.ligne; })[0];
      var col = (el.content.columns || []).filter(function (c) { return c.columnKey === ref.colonne; })[0];
      var cell = row && col ? row.cells[ref.colonne] : null;
      var binding = cell && cell.bindingId ? (el.bindings || []).filter(function (b) { return b.bindingId === cell.bindingId; })[0] : null;
      out.push({ row: ref.ligne, col: ref.colonne, name: ref.ligne + '/' + ref.colonne, present: !!(row && col && cell),
        binding: binding || null, formula: cell && cell.formula || null, covered: !!cov[ref.ligne + '|' + ref.colonne],
        excel: !!el.excelLink, value: cell ? cell.value : null });
    });
    return out;
  }

  function lire(binding) {
    if (!binding || !binding.seriesId || binding.role !== 'cell') return null;
    if (binding.performance) {
      var spec = PP() && PP().specOf(binding);
      if (!spec) return { incompatible: true, motif: 'Configuration de performance non représentable.' };
      return { mode: 'performances', convention: 'relative', spec: spec, seriesId: binding.seriesId, universeId: binding.universeId, bindingId: binding.bindingId };
    }
    if (binding.dateRule && ['report', 'latest', 'ytd', 'fixed', 'offset'].indexOf(binding.dateRule.kind) >= 0) {
      var s = DS().fromRules(binding.dateRule, null, false, undefined);
      return { mode: 'niveau', convention: 'niveau', spec: s, seriesId: binding.seriesId, universeId: binding.universeId, bindingId: binding.bindingId };
    }
    return { incompatible: true, motif: 'Règle de date absente ou inconnue.' };
  }

  function classe(cell) {
    if (cell.excel) return { ok: false, motif: 'Tableau Excel : liaison DataLoader non modifiée.' };
    if (!cell.present) return { ok: false, motif: 'Cellule introuvable.' };
    if (cell.covered) return { ok: false, motif: 'Cellule couverte par une fusion.' };
    if (cell.formula) return { ok: false, motif: 'Formule : non transformée.' };
    if (typeof cell.value === 'string' && cell.value.trim() !== '') return { ok: false, motif: 'Texte : non transformé.' };
    var l = lire(cell.binding);
    if (!l) return { ok: false, motif: 'Cellule non automatisée.' };
    if (l.incompatible) return { ok: false, motif: l.motif };
    return { ok: true, lecture: l };
  }

  function partager(cells) {
    var modes = {}, exclus = 0, motif = '';
    cells.forEach(function (c) {
      var k = classe(c);
      if (!k.ok) { exclus++; motif = k.motif; return; }
      modes[k.lecture.mode] = true;
    });
    var keys = Object.keys(modes);
    if (!keys.length) return { mode: 'aucune', exclus: exclus, motif: motif || 'Aucune cellule compatible.' };
    return { mode: keys.length === 1 ? keys[0] : 'mixed', exclus: exclus };
  }

  function specDe(demande) {
    var err = refuserConvention(demande.mode, demande.convention);
    if (err) return { error: err };
    var perf = demande.mode === 'performances';
    if (demande.spec) {
      var copie = DS().clone(demande.spec);
      copie.perf = perf;
      if (Number.isInteger(demande.seuil)) copie.threshold = demande.seuil;
      return { spec: copie };
    }
    if (demande.reprendre === 'debut') return { chacun: true };
    if (!demande.preset && !demande.debut) return { error: perf ? 'Période requise : aucune période n’est inventée.' : 'Date requise pour le mode Niveau.' };
    if (demande.preset) {
      if (perf && ['today', 'latest', 'custom', '10y'].indexOf(demande.preset) >= 0) return { error: 'Ce raccourci ne définit pas une période de performance.' };
      var p = DS().preset(demande.preset);
      if (!p || p[0] === 'custom') return { error: 'Période inconnue.' };
      var spec = DS().defaultSpec();
      spec.perf = perf; spec.kind = 'rolling'; spec.preset = demande.preset; spec.startN = p[2]; spec.startU = p[3]; spec.endN = 0; spec.endU = 'd';
      if (Number.isInteger(demande.seuil)) spec.threshold = demande.seuil;
      return { spec: spec };
    }
    var fin = perf ? demande.fin : null;
    if (perf && (!fin || fin.kind === 'latest' || demande.debut.kind === 'latest')) return { error: '« Dernière disponible » n’est pas une borne de performance.' };
    if (perf && ((demande.debut.kind === 'fixed') !== (fin.kind === 'fixed'))) return { error: 'Bornes fixe et variable mélangées : non prises en charge.' };
    return { spec: DS().fromRules(demande.debut, fin, perf, Number.isInteger(demande.seuil) ? demande.seuil : 7) };
  }

  function niveauDepuis(lecture) {
    if (!lecture || lecture.mode !== 'performances') return { error: 'Pas de performance dont reprendre le début.' };
    var s = DS().clone(lecture.spec);
    s.perf = false;
    if (s.preset === 'custom' && s.kind === 'fixed') s.fixedEnd = s.fixedStart;
    return { spec: s };
  }

  function itemDe(lecture, ev) {
    var perf = !!ev.performance, rule = TD().cleanRule(perf ? ev.rules.end : ev.rules.start);
    var out = { row: lecture.row, col: lecture.col, seriesId: lecture.seriesId, universeId: lecture.universeId,
      dateRule: rule, observation: { requested: ev.observation.requested, observed: ev.observation.observed }, value: ev.value };
    if (perf) out.performance = ev.performance;
    return out;
  }

  function resoudre(cells, demande, opts) {
    var o = opts || {}, exclus = [], prets = [];
    var err = refuserConvention(demande.mode, demande.convention);
    if (err) return { error: err };
    cells.forEach(function (c) {
      var k = classe(c);
      if (!k.ok) exclus.push({ name: c.name, row: c.row, col: c.col, motif: k.motif });
      else prets.push({ cell: c, lecture: k.lecture });
    });
    if (!prets.length) return { error: 'Aucune cellule compatible.', exclus: exclus };
    if (exclus.length && !o.confirmer) return { error: 'Cellules incompatibles : confirmez le périmètre limité aux cellules compatibles.', exclus: exclus, attente: true };
    var plan = specDe(demande);
    if (plan.error) return { error: plan.error, exclus: exclus };
    var items = [], echecs = [];
    prets.forEach(function (p) {
      var info = o.infos && o.infos[p.lecture.seriesId], freq = info && info.metadata && info.metadata.observationFrequency;
      var spec;
      if (demande.reprendre === 'debut') {
        if (p.lecture.mode === 'performances') {
          var nd = niveauDepuis(p.lecture);
          if (nd.error) { echecs.push({ name: p.cell.name, motif: nd.error }); return; }
          spec = nd.spec;
        } else spec = DS().clone(p.lecture.spec);
        spec.perf = false;
        spec.threshold = TD().tolerance(freq);
      } else if (demande.spec) {
        spec = DS().clone(demande.spec);
        if (Number.isInteger(demande.seuil)) spec.threshold = demande.seuil;
        else if (!demande.conserverSeuil) spec.threshold = TD().tolerance(freq);
      } else {
        spec = DS().clone(plan.spec);
        if (!Number.isInteger(demande.seuil)) spec.threshold = TD().tolerance(freq);
      }
      var ev = DS().evaluate(spec, (o.points && o.points[p.lecture.seriesId]) || [], { frequency: freq, source: sourceDe(info), reporting: TD().parisToday() });
      if (ev.value === null || (ev.confirmations && ev.confirmations.length)) {
        echecs.push({ name: p.cell.name, motif: (ev.errors && ev.errors[0]) || 'Observation au-delà du seuil : confirmation humaine requise, rien n’est appliqué.' });
        return;
      }
      var lecture = { row: p.cell.row, col: p.cell.col, seriesId: p.lecture.seriesId, universeId: p.lecture.universeId };
      items.push(itemDe(lecture, ev));
    });
    var tout = exclus.concat(echecs), vu = empreinte(tout);
    if (echecs.length && (o.perimetre == null || o.perimetre !== vu)) return { error: 'Certaines cellules ne peuvent pas être calculées. Confirmez le périmètre affiché.', exclus: tout, attente: true, perimetre: vu };
    if (o.perimetre != null && o.perimetre !== vu) return { error: 'Le périmètre confirmé ne correspond plus. Une nouvelle confirmation est requise.', exclus: tout, attente: true, perimetre: vu };
    if (!items.length) return { error: 'Aucune cellule calculable.', exclus: tout };
    return { items: items, exclus: o.confirmer ? tout : exclus, perimetre: vu };
  }

  function empreinte(liste) {
    return (liste || []).map(function (x) { return (x.name || '') + '|' + (x.motif || ''); }).sort().join('\n');
  }

  function entierSaisi(texte) {
    var s = typeof texte === 'string' ? texte.trim() : '';
    if (!/^(0|[1-9]\d{0,4})$/.test(s)) return { error: 'Recul : entier de 0 à 36500 attendu.' };
    var n = Number(s);
    if (!Number.isInteger(n) || n > 36500) return { error: 'Recul : entier de 0 à 36500 attendu.' };
    return { n: n };
  }

  function dateSaisie(texte) {
    if (typeof texte !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(texte)) return { error: 'Date AAAA-MM-JJ attendue.' };
    var p = texte.split('-'), d = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2]));
    if (d.getUTCFullYear() !== +p[0] || d.getUTCMonth() !== +p[1] - 1 || d.getUTCDate() !== +p[2]) return { error: 'Date inexistante.' };
    return { date: texte };
  }

  function ligneSceau(c) {
    var b = c.binding || {}, p = b.performance || null;
    return { n: c.name, present: !!c.present, couvert: !!c.covered, excel: !!c.excel, formule: c.formula ? c.formula.expr || true : null, valeur: c.value,
      id: b.bindingId || null, serie: b.seriesId || null, univers: b.universeId || null, role: b.role || null,
      regle: b.dateRule || null, perf: p ? { v: p.version || null, s: p.startRule || null, m: p.maxAgeDays, a: p.anchor || null } : null };
  }
  function sceau(pack) {
    var el = pack.element || {};
    return JSON.stringify({ projet: pack.projetId || null, reporting: pack.reportingDate || null, slide: pack.slideId || null,
      element: el.elementId || null, refs: pack.refs || [],
      cellules: (pack.cells || []).map(ligneSceau), sources: (pack.sources || []).map(ligneSceau) });
  }

  DM.perfMode = { sourceDe: sourceDe, refuserConvention: refuserConvention, cellulesDe: cellulesDe, lire: lire, classe: classe,
    partager: partager, specDe: specDe, niveauDepuis: niveauDepuis, resoudre: resoudre, sceau: sceau, empreinte: empreinte,
    entierSaisi: entierSaisi, dateSaisie: dateSaisie };
})(window.DeckMaker = window.DeckMaker || {});
