/* =============================================================================
   Trame — PHASE 9 (P9-12) : AUTOMATISATION SPÉCIALE (objets reliés à un classeur Excel du serveur)
   -----------------------------------------------------------------------------
   Une automatisation = un VRAI tableau ou graphique Trame portant `excelLink` (contrat poc-2 additif). Aucun second
   moteur : les objets sont rendus, modifiés, enregistrés et exportés comme les autres ; toute modification du projet
   passe par commit() (une étape Annuler / Rétablir, validation du contrat).

   Règles (arbitrages A1–A13 du 16/11) :
   - Données contrôlées par Excel tant que la liaison existe (A7) : valeurs, structure des tableaux, séries des graphiques.
     La mise en forme reste libre et PRIORITAIRE : l'actualisation ne remplace que les données (A8).
   - Correspondance par identité : colonnes = identifiant Excel (tableau nommé) ou en-tête (nom défini) ; lignes = libellé
     de la 1re colonne (unique, non vide) ; séries = nom ; parts = libellé. Identités ambiguës : seule une séquence
     identique (même ordre) est acceptée, sinon REFUS — jamais de style transféré au hasard.
   - Erreur Excel, texte d'erreur Bloomberg, formule sans résultat : objet refusé par le serveur, dernières données gardées.
   - Statuts (vert, orange, rouge, gris) en mémoire seulement : jamais enregistrés ni exportés ; aucune garantie de
     fraîcheur Bloomberg (les valeurs sont celles enregistrées dans le classeur).

   Publie : DeckMaker.excelAutomation = { open(ctx), lockViolation(before, after), collect(project), build, compare,
            apply, statusOf } (fonctions pures testables sans navigateur).
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts, U = DM.utils;
  var NBSP = String.fromCharCode(160);
  var checks = Object.create(null);   // automationId → dernier contrôle (mémoire de la session, jamais enregistré)
  var KIND_LABEL = { table: 'Tableau', chart: 'Graphique' };
  var STATUS_LABEL = { ok: 'Opérationnelle', warning: 'Actualisation nécessaire', error: 'Erreur', pending: 'Contrôle en cours', neutral: 'Non vérifiée' };

  /* --- outils ---------------------------------------------------------------------------------------------- */
  function esc(s) { return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function clone(o) { return o === undefined ? undefined : JSON.parse(JSON.stringify(o)); }
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function frDay(iso) { return typeof iso === 'string' && /^\d{4}-\d{2}-\d{2}/.test(iso) ? iso.slice(8, 10) + '/' + iso.slice(5, 7) + '/' + iso.slice(0, 4) : '—'; }
  function frStamp(iso) {
    var d = iso ? new Date(iso) : null;
    if (!d || isNaN(d.getTime())) return '—';
    return pad(d.getDate()) + '/' + pad(d.getMonth() + 1) + '/' + d.getFullYear() + ' à ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
  }
  function nowIso() { return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'); }
  function sameValue(a, b) {
    if (typeof a === 'number' && typeof b === 'number') return Math.abs(a - b) <= 1e-12 * Math.max(1, Math.abs(a), Math.abs(b));
    return a === b;
  }
  function show(v) { return v === null || v === undefined || v === '' ? '(vide)' : typeof v === 'number' ? String(v).replace('.', ',') : String(v); }
  /* P12-28 : une erreur Excel (type « e » du lecteur) est CONSERVÉE comme texte d'erreur visible dans la cellule, avec le code affiché
     par Excel en français pour les sept erreurs classiques ; les autres codes et les messages Bloomberg restent tels quels. Elle n'est
     jamais un nombre : le moteur de formules la reconnaît (formula-preview.js, excelErrorProblem) et propage l'erreur aux calculs. */
  var EXCEL_ERROR_FR = { '#NULL!': '#NUL!', '#VALUE!': '#VALEUR!', '#NAME?': '#NOM?', '#NUM!': '#NOMBRE!' };
  function errorText(code) {
    var raw = String(code === undefined || code === null ? '' : code).trim();
    if (/^Requesting Data/i.test(raw)) raw = '#N/A ' + raw;   // P12-28 C2 : message Bloomberg sans « # » conservé préfixé (parité excel_source.texte_erreur)
    return Object.prototype.hasOwnProperty.call(EXCEL_ERROR_FR, raw.toUpperCase()) ? EXCEL_ERROR_FR[raw.toUpperCase()] : raw || '#ERREUR';
  }
  /** Valeur TRAME d'une cellule Excel typée par le serveur (erreur de cellule : texte d'erreur ; valeur illisible ou formule sans résultat : refusées en amont). */
  function cellValue(c) {
    if (!c || c.k === 'vide') return '';
    if (c.k === 'e') return errorText(c.v);
    if (c.k === 'n') return c.v;
    if (c.k === 'd') return frDay(c.v);
    if (c.k === 'b') return c.v ? 'VRAI' : 'FAUX';
    return String(c.v === undefined ? '' : c.v);
  }
  function most(list) {
    var n = Object.create(null), best = null;
    list.forEach(function (v) { if (v === undefined || v === null) return; var k = JSON.stringify(v); n[k] = (n[k] || 0) + 1; if (best === null || n[k] > n[best]) best = k; });
    return best === null ? null : JSON.parse(best);
  }
  function freeKey(prefix, used) { var i = 1; while (used[prefix + i]) i += 1; used[prefix + i] = true; return prefix + i; }
  function sourceKey(s) { return s.root + '|' + s.path; }
  function display(s) { return s.root + '\\' + s.path.replace(/\//g, '\\'); }
  function fileName(s) { return s.path.split('/').pop(); }
  /** P11-37 B : même règle que le serveur (excel_source.normaliser_chemin) : espaces extérieurs, UNE paire de guillemets enveloppants
      appariés (droits ou typographiques), espaces intérieurs de la paire. Le serveur reste seul juge de l'emplacement autorisé. */
  var QUOTE_PAIRS = { '"': '"', '“': '”' }, QUOTES = '"“”„‟«»';
  function normalizePath(text) {
    var s = String(text === null || text === undefined ? '' : text).trim();
    if (s.length >= 2 && QUOTE_PAIRS[s.charAt(0)] === s.charAt(s.length - 1)) s = s.slice(1, -1).trim();
    return s;
  }
  function pathProblem(s) {
    if (s && (QUOTES.indexOf(s.charAt(0)) !== -1 || QUOTES.indexOf(s.charAt(s.length - 1)) !== -1 || s.indexOf('"') !== -1)) {
      return 'Chemin du fichier Excel invalide : guillemets mal appariés (utilisez le chemin tel que copié par Windows, avec ou sans guillemets autour).';
    }
    return null;
  }

  /* --- inventaire du projet -------------------------------------------------------------------------------- */
  function links(project) {
    var out = [];
    (project.slides || []).forEach(function (s, i) {
      (s.elements || []).forEach(function (e) {
        if (e && e.excelLink && typeof e.excelLink === 'object') out.push({ slideId: s.slideId, slideIndex: i, element: e, link: e.excelLink });
      });
    });
    return out;
  }
  function counters(list) {
    var files = {};
    list.forEach(function (x) { files[sourceKey(x.link.source)] = true; });
    return { files: Object.keys(files).length, tables: list.filter(function (x) { return x.link.kind === 'table'; }).length,
      charts: list.filter(function (x) { return x.link.kind === 'chart'; }).length };
  }

  /* --- A7 : données contrôlées par la source ----------------------------------------------------------------- */
  function dataSig(e) {
    var c = e.content || {};
    if (e.kind === 'table') {
      return JSON.stringify([e.bindings || [], (c.columns || []).map(function (x) { return [x.columnKey, x.header]; }),
        (c.rows || []).map(function (r) { return [r.rowKey, Object.keys(r.cells || {}).sort().map(function (k) { var x = r.cells[k] || {}; return [k, x.value, x.bindingId || null, x.formula || null]; })]; })]);
    }
    if (e.kind === 'chart') {
      var pie = c.chartType === 'pie' || c.chartType === 'doughnut';
      return JSON.stringify([e.bindings || [], pie, c.xKind, (c.series || []).map(function (s) { return [s.seriesKey, s.label, s.cachedPoints, s.bindingId || null, s.xSource || null]; }),
        (c.slices || []).map(function (p) { return [p.sliceKey, p.label, p.value, p.bindingId || null]; })]);
    }
    return '';
  }
  /** Message de refus si une modification ordinaire (hors Automatisation spéciale) touche les données ou la liaison d'un
      objet relié à Excel ; null sinon. Supprimer ou copier l'objet reste permis (la copie garde la liaison, A11). */
  /* P10-18 (arbitrage 2C, évolution ciblée de A7) : pour un TABLEAU relié, l'ordre des lignes (tri) et les valeurs des
     cellules de données (modification locale, remplacée par Excel à la prochaine actualisation réussie) ne sont plus
     verrouillés. Restent verrouillés : liaisons, colonnes et intitulés, ensemble des lignes (ajout / suppression),
     identifiants source (ligne d'en-tête Excel et 1re colonne des libellés), formules (création ou modification).
     Graphiques : signature A7 inchangée (dataSig). */
  function lockSig(e) {
    if (e.kind !== 'table') return dataSig(e);
    var c = e.content || {}, head = e.excelLink && e.excelLink.keys ? e.excelLink.keys.headerRow : null;
    var first = c.columns && c.columns[0] ? c.columns[0].columnKey : null;
    return JSON.stringify([e.bindings || [], (c.columns || []).map(function (x) { return [x.columnKey, x.header]; }),
      (c.rows || []).map(function (r) {
        return [r.rowKey, Object.keys(r.cells || {}).sort().map(function (k) {
          var x = r.cells[k] || {}, ident = r.rowKey === head || k === first;
          return [k, ident ? x.value : null, x.bindingId || null, x.formula ? x.formula.expr : null];
        })];
      }).sort(function (a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0; })]);
  }
  function lockViolation(before, after) {
    var message = null, linked = Object.create(null), existed = Object.create(null);
    (before.slides || []).forEach(function (s) {
      (s.elements || []).forEach(function (e) { existed[e.elementId] = true; if (e.excelLink) linked[e.elementId] = e; });
    });
    (after.slides || []).forEach(function (s) {
      (s.elements || []).forEach(function (e) {
        if (message || (!e.excelLink && !linked[e.elementId])) return;
        if (!existed[e.elementId]) return;   // objet nouveau (copie, collage) : liaison conservée (A11)
        var p = linked[e.elementId] || { excelLink: null, kind: e.kind, content: {}, bindings: [] };
        if (!p.excelLink && !e.excelLink) return;
        if (JSON.stringify(p.excelLink || null) !== JSON.stringify(e.excelLink || null)) {
          message = 'La liaison Excel de « ' + (p.excelLink || e.excelLink).name + ' » se modifie uniquement depuis Automatisation spéciale (bouton Excel).';
        } else if (lockSig(p) !== lockSig(e)) {
          message = (e.kind === 'table' ? 'Tableau' : 'Graphique') + ' relié à Excel (« ' + e.excelLink.name + ' ») : ses données et sa structure viennent du classeur. ' +
            (e.kind === 'table' ? 'La mise en forme, le tri et les valeurs des cellules de données restent libres (valeurs remplacées par Excel à la prochaine actualisation) ; libellés, en-têtes, lignes, colonnes et formules se modifient dans Excel.'
              : 'La mise en forme reste libre ; supprimez la liaison (Automatisation spéciale) pour modifier les données.');
        }
      });
    });
    return message;
  }

  /* --- première importation : véritable objet Trame ------------------------------------------------------------ */
  function fontOk(name) { return typeof name === 'string' && /^[^"\\<>{};]{1,64}$/.test(name); }   // même règle que le contrat (isFontName)
  /* P10-18 D10 : colonne dont toutes les cellules non vides sont de VRAIES dates Excel (type « d » du lecteur) : format
     date existant du contrat (valeur JJ/MM/AAAA inchangée, tri chronologique). Jamais déduit du texte d'une cellule. */
  var DATE_FORMAT = { kind: 'date', decimals: 0, currency: null };
  function onlyDates(cells) {
    var full = cells.filter(function (c) { return c && c.k !== 'vide' && c.k !== 'e'; });   // P12-28 : une erreur Excel n'empêche pas le format date de la colonne
    return full.length > 0 && full.every(function (c) { return c.k === 'd'; });
  }
  /* P10-18 D13 : format de CELLULE imposé par le type Excel quand il diffère de celui de la colonne (colonne mixte) : vraie date
     → date ; texte dans une colonne de dates → texte ; nombre dans une colonne de dates → format numérique de la cellule. Le
     moteur de tri voit alors les vrais types et refuse un mélange (protection existante). null : rien à imposer. */
  function typed(c, colFormat) {
    var col = (colFormat && colFormat.kind) || 'text';
    if (c && c.k === 'd') return col === 'date' ? null : clone(DATE_FORMAT);
    if (col !== 'date' || !c) return null;
    if (c.k === 's' || c.k === 'e') return { kind: 'text', decimals: 0, currency: null };   // P12-28 : une erreur Excel est un texte d'erreur, jamais une date
    if (c.k === 'n') return tableFormat([c]);
    return null;
  }
  /** D13 : à chaque actualisation, formats de type des cellules de données réévalués (un type peut changer dans Excel) ; un
      format de type devenu faux (date sur une cellule qui n'en est plus une, texte sur une date d'une colonne de dates) est
      retiré ; les autres styles et formats de la cellule sont conservés. */
  function retype(cellStyles, rowKey, colKey, c, colFormat) {
    var cs = cellStyles[rowKey] && cellStyles[rowKey][colKey], cur = cs && cs.format, want = typed(c, colFormat);
    if (want) {
      if (!cur || cur.kind !== want.kind) { cellStyles[rowKey] = cellStyles[rowKey] || {}; cellStyles[rowKey][colKey] = Object.assign({}, cs || {}, { format: want }); }
      return;
    }
    var isDate = !!(c && c.k === 'd');
    // D14 : une vraie date dans une colonne de dates ne garde AUCUN format de cellule d'un autre type (texte, number, percent,
    // currency, bps) ; seul ce format est retiré, les autres propriétés de la cellule sont conservées.
    if (cur && ((cur.kind === 'date' && !isDate) || (cur.kind !== 'date' && isDate && colFormat && colFormat.kind === 'date'))) {
      delete cs.format;
      if (!Object.keys(cs).length) delete cellStyles[rowKey][colKey];
    }
  }
  /** D15 : formats de cellule APRÈS application de la lecture (mêmes règles que applyTable : typed / retype), calcul PUR sur
      une copie. Renvoie { styles, changes } ; changes = cellules existantes dont le format de type change (libellé, avant, après). */
  function retypedStyles(el, obj, plan) {
    var styles = clone((el.style && el.style.cellStyles) || {}), changes = [], cols = (el.style && el.style.columnStyles) || {};
    var before = (el.style && el.style.cellStyles) || {};
    obj.rows.forEach(function (r, i) {
      var rk = plan.rowKey[i], key = rk || '\u0000nouvelle' + i;
      plan.colKey.forEach(function (ck, j) {
        if (!ck) return;
        var colFormat = (cols[ck] || {}).format || { kind: 'text' };
        retype(styles, key, ck, r.cells[j], colFormat);
        if (!rk) return;
        var a = ((before[rk] || {})[ck] || {}).format, b = ((styles[rk] || {})[ck] || {}).format;
        if (JSON.stringify(a || null) !== JSON.stringify(b || null)) {
          changes.push({ where: (r.label || 'Ligne ' + (i + 1)) + ' / ' + (obj.columns[j].header || ck), before: a ? a.kind : 'hérité', after: b ? b.kind : 'hérité' });
        }
      });
    });
    return { styles: styles, changes: changes };
  }
  function tableFormat(cells) {
    if (onlyDates(cells)) return clone(DATE_FORMAT);
    var nums = cells.filter(function (c) { return c && c.k === 'n'; });
    if (!nums.length) {
      // P12-28 : colonne SANS aucun nombre mais dont des cellules sont en erreur : format numérique DÉCLARÉ par Excel pour ces cellules
      // (jamais une valeur) ; sans lui, une correction ultérieure dans Excel afficherait les nombres sans leur format.
      var declared = cells.filter(function (c) { return c && c.k === 'e' && c.fmt && (c.fmt.kind === 'percent' || c.fmt.kind === 'number'); });
      if (declared.length) { var d = most(declared.map(function (c) { return c.fmt; })); return { kind: d.kind, decimals: Math.min(6, d.decimals || 0), currency: null }; }
      return { kind: 'text', decimals: 0, currency: null };
    }
    var f = most(nums.map(function (c) { return c.fmt || { kind: 'number', decimals: 0 }; }));
    return { kind: f.kind, decimals: Math.min(6, f.decimals || 0), currency: null };
  }
  function cellStyleFrom(c, base, colFormat, isHeader) {
    var st = c && c.st || {}, out = {};
    if (st.background) out.background = st.background;
    if (st.color) out.color = st.color;
    if (st.bold) out.bold = true;
    if (st.italic) out.italic = true;
    if (st.underline) out.underline = true;
    if (st.fontFamily && st.fontFamily !== base.fontFamily && fontOk(st.fontFamily)) out.fontFamily = st.fontFamily;
    if (typeof st.fontSizePt === 'number' && st.fontSizePt !== base.fontSizePt) out.fontSizePt = Math.max(1, Math.min(4000, st.fontSizePt));
    if (st.align && st.align !== base.align) out.align = st.align;
    if (isHeader) out.format = { kind: 'text', decimals: 0, currency: null };
    else if (typed(c, colFormat)) out.format = typed(c, colFormat);   // D13 : vraie date dans une colonne mixte, texte dans une colonne de dates
    else if (c && c.k === 'n' && c.fmt) {
      var f = { kind: c.fmt.kind, decimals: Math.min(6, c.fmt.decimals || 0), currency: null };
      if (f.kind !== colFormat.kind || f.decimals !== colFormat.decimals) out.format = f;
    }
    return out;
  }
  function buildTable(obj, size) {
    var used = {};
    var cols = obj.columns.map(function (c) { return { id: c.id, key: freeKey('c', used), header: c.header, widthPt: c.widthPt || 48 }; });
    var rows = [];
    if (obj.headerCells) rows.push({ key: freeKey('r', used), header: true, cells: obj.headerCells, heightPt: obj.headerHeightPt, label: null });
    obj.rows.forEach(function (r) { rows.push({ key: freeKey('r', used), cells: r.cells, heightPt: r.heightPt, label: r.label }); });
    var body = [];
    obj.rows.forEach(function (r) { r.cells.forEach(function (c) { body.push(c); }); });
    var fam = most(body.map(function (c) { return c.st && fontOk(c.st.fontFamily) ? c.st.fontFamily : null; })) || (obj.font && fontOk(obj.font.fontFamily) ? obj.font.fontFamily : 'Calibri');
    var fsz = most(body.map(function (c) { return c.st && c.st.fontSizePt; })) || 11;
    var style = { fontFamily: fam, fontSizePt: Math.max(1, Math.min(4000, fsz)), bodyBackground: '#FFFFFF', bodyColor: '#000000', borderColor: '#000000',
      border: { widthPt: 0.75, dash: 'solid', inner: 'all', outer: true }, zebra: false, showHeader: false, columnStyles: {}, rowStyles: {}, cellStyles: {} };
    var total = cols.reduce(function (s, c) { return s + c.widthPt; }, 0) || 1;
    cols.forEach(function (c, i) {
      var colCells = obj.rows.map(function (r) { return r.cells[i]; });
      var format = tableFormat(colCells);
      var align = most(colCells.map(function (x) { return x && x.st && x.st.align; })) || (format.kind === 'text' ? 'left' : 'right');
      style.columnStyles[c.key] = { align: align, widthRatio: Math.round(c.widthPt / total * 10000) / 10000, format: format };
      c.format = format; c.align = align;
    });
    rows.forEach(function (r) {
      if (typeof r.heightPt === 'number') style.rowStyles[r.key] = { heightPt: Math.max(4, Math.min(400, Math.round(r.heightPt * 100) / 100)) };
      cols.forEach(function (c, i) {
        var cs = cellStyleFrom(r.cells[i], { fontFamily: fam, fontSizePt: style.fontSizePt, align: c.align }, c.format, !!r.header);
        if (Object.keys(cs).length) (style.cellStyles[r.key] = style.cellStyles[r.key] || {})[c.key] = cs;
      });
    });
    if (!Object.keys(style.rowStyles).length) delete style.rowStyles;
    if (!Object.keys(style.cellStyles).length) delete style.cellStyles;
    var el = U.createElement('table');
    el.content = {
      columns: cols.map(function (c) { return { columnKey: c.key, header: c.header || '' }; }),
      rows: rows.map(function (r) {
        var cells = {};
        cols.forEach(function (c, i) { cells[c.key] = { value: cellValue(r.cells[i]), bindingId: null }; });
        return { rowKey: r.key, cells: cells };
      })
    };
    el.style = style;
    var h = rows.reduce(function (s, r) { return s + (typeof r.heightPt === 'number' ? r.heightPt : 15); }, 0);
    var w = total / size.widthPt, hh = h / size.heightPt;
    el.layout = { x: w < 0.96 ? Math.round((1 - w) / 2 * 10000) / 10000 : 0.02, y: hh < 0.9 ? Math.round((1 - hh) / 2 * 10000) / 10000 : 0.05,
      width: Math.min(2, Math.round(w * 10000) / 10000), height: Math.min(2, Math.round(hh * 10000) / 10000), rotation: 0 };
    var keys = { columns: cols.map(function (c) { return [c.id, c.key]; }),
      rows: rows.filter(function (r) { return !r.header; }).map(function (r) { return [r.label, r.key]; }),
      headerRow: rows[0] && rows[0].header ? rows[0].key : null };
    fitToEngine(el, size);
    return { element: el, keys: keys };
  }
  /** fn(tableStructure) au format de slide `size` (le rendu mesure à ce format), format précédent rétabli ; null sans moteur de tableaux. */
  function inEngine(size, fn) {
    var S = DM.workspace && DM.workspace.tableStructure, R = DM.workspace && DM.workspace.render;
    if (!DM.workspace || !DM.workspace.tables || !S) return null;
    var old = R && R.slideSize ? R.slideSize() : null;
    if (R && R.setSlideSize) R.setSlideSize(size);
    try { return fn(S); } finally { if (old && R.setSlideSize) R.setSlideSize(old); }
  }
  /** Cadre assez grand pour le moteur de tableaux Trame (mêmes calculs que le rendu : largeur minimale, hauteurs
      naturelles) : il ne fait que GRANDIR — jamais de police réduite à l'affichage (P8-10B) ni de compression ; position
      inchangée (débordement de la slide signalé par placement()). Hors navigateur (tests Node) : cadre calculé gardé. */
  function fitToEngine(el, size) {
    var T = DM.workspace && DM.workspace.tables, S = DM.workspace && DM.workspace.tableStructure;
    if (!T || !S || !T.naturalHeights || !S.neededHeightPt) return;
    var R = DM.workspace.render, old = R && R.slideSize ? R.slideSize() : null;
    if (R && R.setSlideSize) R.setSlideSize(size);
    try {
      var nat = T.naturalHeights(el);
      if (isFinite(nat.minWidthPt) && nat.minWidthPt > el.layout.width * size.widthPt + 0.01) {
        el.layout.width = Math.min(2, Math.ceil(nat.minWidthPt / size.widthPt * 10000) / 10000);
      }
      var need = S.neededHeightPt(el) / size.heightPt;
      if (need > el.layout.height + 1e-4) el.layout.height = Math.min(2, Math.ceil(need * 10000) / 10000);
    } finally {
      if (old && R.setSlideSize) R.setSlideSize(old);
    }
  }
  function isPie(t) { return t === 'pie' || t === 'doughnut'; }
  function buildChart(obj) {
    var el = U.createElement('chart');
    var style = clone(obj.style), used = {};
    el.bindings = [];
    if (isPie(obj.chartType)) {
      var slices = obj.slices.map(function (p) { return { sliceKey: freeKey('p', used), label: p.label, value: p.value, bindingId: null }; });
      el.content = { chartType: obj.chartType, xKind: 'category', series: [], slices: slices };
      style.seriesStyles = {};
      style.sliceStyles = {};
      slices.forEach(function (p, i) { style.sliceStyles[p.sliceKey] = { color: obj.slices[i].color }; });
      el.style = style;
      return { element: el, keys: { slices: slices.map(function (p, i) { return [obj.slices[i].label, p.sliceKey]; }) } };
    }
    var series = obj.series.map(function (s) { return { seriesKey: freeKey('s', used), label: s.name, bindingId: null, cachedPoints: clone(s.points) }; });
    el.content = { chartType: obj.chartType, xKind: obj.xKind, series: series };
    var ss = {};
    series.forEach(function (s, i) { ss[s.seriesKey] = obj.style.seriesStyles[i]; });
    style.seriesStyles = ss;
    el.style = style;
    return { element: el, keys: { series: series.map(function (s, i) { return [obj.series[i].name, s.seriesKey]; }) } };
  }
  /** Conventions numériques de l'objet lu, par clé Trame (colonne, série) ou « slices » (camembert). */
  function scalesOf(obj, keys) {
    var out = {};
    if (obj.type === 'table') (keys.columns || []).forEach(function (p, i) { if (sourceScale(obj, i)) out[p[1]] = sourceScale(obj, i); });
    else if (isPie(obj.chartType)) { if (obj.scale) out.slices = obj.scale; if (obj.xscale) out['slices:x'] = obj.xscale; }
    else (keys.series || []).forEach(function (p, i) { if (obj.series[i].scale) out[p[1]] = obj.series[i].scale; if (obj.series[i].xscale) out[p[1] + ':x'] = obj.series[i].xscale; });
    return out;
  }
  /** Objet Trame complet d'une première importation (données réelles, mise en forme initiale, liaison). */
  function build(obj, meta, size) {
    var b = obj.type === 'chart' ? buildChart(obj) : buildTable(obj, size);
    var el = b.element;
    el.name = meta.name.slice(0, 120);
    el.description = (obj.type === 'chart' ? 'Graphique' : 'Tableau') + ' relié à Excel (Automatisation spéciale)';
    el.detection = { detected: true, origin: 'user-inserted' };
    el.excelLink = { automationId: U.createId('automation'), name: meta.name, kind: el.kind,
      source: { root: meta.source.root, path: meta.source.path, sheet: obj.sheet, objectType: obj.objectType, objectName: obj.name, scope: obj.scope || null },
      keys: b.keys, scales: scalesOf(obj, b.keys), lastRefresh: { at: nowIso(), sha256: meta.sha256, signature: obj.signature } };
    if (el.kind === 'table') el.excelLink.identity = meta.identity === 'position' ? 'position' : 'label';   // P11-37 : mode enregistré (absent = label sur les anciennes liaisons)
    return el;
  }

  /* --- comparaison avant actualisation ----------------------------------------------------------------------- */
  /** D2 : convention numérique des valeurs (« percent » = valeurs × 100 par la lecture, « plain » = brutes, « none », « mixed:… »).
      Enregistrée dans excelLink.scales ; absente (ancien projet) : déduite du format Trame, refus en cas d'écart. */
  var SCALE_LABEL = { percent: 'pourcentage (× 100)', plain: 'nombre brut', none: 'sans nombre' };
  function scaleLabel(v) { return v && v.indexOf('mixed') === 0 ? 'mixte' : SCALE_LABEL[v] || 'inconnue'; }
  function isMixed(v) { return typeof v === 'string' && v.indexOf('mixed') === 0; }
  function oldScale(link, key) { var v = link.scales && link.scales[key]; return typeof v === 'string' ? v : undefined; }
  /** null si compatible, sinon message de refus (aucune erreur d'échelle ×100 silencieuse). */
  function scaleProblem(what, before, after) {
    if (after === undefined || after === null) return 'Convention numérique de « ' + what + ' » non vérifiable (lecture sans information d\'échelle) : actualisation refusée.';
    if (before === undefined && after !== 'none') return 'Convention numérique initiale de « ' + what + ' » inconnue (liaison créée avant l\'enregistrement des conventions) : actualisation refusée par prudence (risque d\'erreur × 100). Supprimez puis recréez l\'automatisation.';
    if (before === undefined || before === 'none' || after === 'none' || before === after) return null;
    return 'Convention numérique modifiée dans Excel pour « ' + what + ' » : ' + scaleLabel(before) + ' → ' + scaleLabel(after) +
      '. Actualisation refusée pour éviter une erreur d\'échelle (× 100) : rétablissez le format d\'origine dans Excel, ou supprimez puis recréez l\'automatisation. Dernières données conservées.';
  }
  /** P12-28 C3 : convention numérique de la SOURCE pour une colonne lue. Colonne sans aucun nombre mais dont les cellules en erreur déclarent toutes le
      même format numérique dans Excel (Pourcentage → « percent », autre nombre → « plain ») : cette convention déclarée est enregistrée dans
      excelLink.scales dès l'importation, indépendamment du format d'AFFICHAGE de TRAME (modifiable par l'utilisateur). Déclarations absentes
      ou contradictoires : « none » (aucune convention devinée). */
  function sourceScale(obj, i) {
    var s = obj.columns[i].scale;
    if (s !== 'none') return s;
    var kinds = {};
    obj.rows.forEach(function (r) { var c = r.cells[i]; if (c && c.k === 'e') kinds[c.fmt && (c.fmt.kind === 'percent' || c.fmt.kind === 'number') ? c.fmt.kind : 'inconnu'] = 1; });   // C4 : toute erreur sans format déclaré rend la convention indéterminée
    var k = Object.keys(kinds);
    return k.length === 1 && k[0] !== 'inconnu' ? (k[0] === 'percent' ? 'percent' : 'plain') : 'none';
  }
  /** P12-28 C3 : lien (V272/V284 ou erreurs sans format déclaré) dont la colonne ne contient QUE des erreurs et dont la convention enregistrée est « none » :
      la convention historique ne peut pas être établie de façon fiable (le format TRAME a pu être modifié) → les premiers nombres sont refusés. */
  function legacyUnknownScale(el, key, before, after) {
    if (before !== 'none' || after === 'none') return false;
    var vals = [];
    var hk = el.excelLink && el.excelLink.keys && el.excelLink.keys.headerRow;
    (el.content.rows || []).forEach(function (r) { if (r.rowKey === hk) return; var c = r.cells && r.cells[key]; if (c && c.value !== null && c.value !== undefined && c.value !== '') vals.push(c.value); });
    return vals.length > 0 && vals.every(function (v) { return typeof v === 'string' && v.charAt(0) === '#'; });
  }
  function keepScale(link, key, after) { return after && after !== 'none' ? after : oldScale(link, key) || after || 'none'; }
  /** Correspondance d'identités : { map: identité → clé, mode } ou { error }. Unicité exigée, sinon séquence identique. */
  function uniqueIds(ids) { var seen = {}; return ids.every(function (x) { if (!x || seen[x]) return false; seen[x] = true; return true; }); }
  /** P11-37 C : identification PAR POSITION (choix explicite enregistré dans excelLink.identity) : la n-ième ligne d'Excel (ordre
      d'Excel à la dernière actualisation, jamais l'ordre visuel de Trame) reprend la clé de la n-ième ligne enregistrée ; les
      positions en plus sont des ajouts, celles en moins des suppressions. Aucune identité n'est supposée : un échange de lignes
      dans Excel est indétectable (assumé en choisissant ce mode). */
  function matchByPosition(oldPairs, newIds) {
    return { positional: newIds.map(function (x, i) { return i < oldPairs.length ? oldPairs[i][1] : null; }), mode: 'position', before: oldPairs.length, after: newIds.length };
  }
  function isPositionMode(link) { return !!link && link.identity === 'position'; }
  /** Libellés de lignes vides ou en double d'un objet Excel de type tableau : liste lisible (« Fonds A ×3 », « (vide) »), vide si tous distincts. */
  function duplicateLabels(obj) {
    if (!obj || obj.type !== 'table') return [];
    var count = {}, out = [];
    (obj.rows || []).forEach(function (r) { var k = r.label || ''; count[k] = (count[k] || 0) + 1; });
    Object.keys(count).forEach(function (k) { if (count[k] > 1 || !k) out.push((k || '(vide)') + (count[k] > 1 ? ' ×' + count[k] : '')); });
    return out;
  }
  /** P11-37 D9 (branché sur P11-10 à la réunification V210) : règles de mise en forme conditionnelle liées à une IDENTITÉ financière
      (ligne désignée par son rowKey, série), lues dans le moteur DeckMaker.conditionalFormat. Elles bloquent le passage « par libellé » →
      « par position » : jamais de conversion silencieuse en règle positionnelle. Échec FERMÉ : si le moteur n'est pas chargé, le même
      prédicat est appliqué directement aux règles enregistrées (jamais de liste vide par défaut). */
  function identityBoundRules(el) {
    var CF = DM.conditionalFormat;
    if (CF && typeof CF.identityBound === 'function') return CF.identityBound(el);
    var rules = el && el.style && Array.isArray(el.style.conditionalRules) ? el.style.conditionalRules : [];
    return rules.filter(function (r) { return r && r.type === 'permanent' && (r.match === 'row' ? typeof r.rowKey === 'string' && r.rowKey.length > 0 : r.match === 'series'); });
  }
  /** V211 (D9) : null si la modification est permise, sinon la raison. Tableau lié à Excel PAR POSITION : toute règle de mise en forme
      conditionnelle liée à une identité financière (ligne désignée, série) CRÉÉE ou MODIFIÉE (absente à l'identique de l'état courant)
      est refusée ; les règles ordinaires (valeurs, seuils, signes…) et les règles d'identité déjà présentes et inchangées sont conservées.
      Aucune règle existante n'est supprimée ni modifiée par ce contrôle. */
  function identityRulesProblem(cur, next) {
    if (!next || next.kind !== 'table' || !next.excelLink || next.excelLink.identity !== 'position') return null;
    var before = identityBoundRules(cur).map(function (r) { return JSON.stringify(r); });
    var added = identityBoundRules(next).filter(function (r) { return before.indexOf(JSON.stringify(r)) === -1; });
    if (!added.length) return null;
    return 'Tableau lié à Excel par position : une règle de mise en forme conditionnelle liée à une ligne ou à une série (identité) suivrait la position dans Excel et non l' + "'" + 'identité. ' +
      'Créer ou modifier une telle règle est refusé (' + added.length + ' règle' + (added.length > 1 ? 's' : '') + '), rien n' + "'" + 'est appliqué. Utilisez une règle basée sur les valeurs, un seuil ou un signe, ou passez la liaison en mode par libellé.';
  }
  /** null si le passage au mode demandé est permis, sinon la raison (message affichable). Aucune conversion silencieuse. */
  function identityChangeProblem(el, wanted) {
    var link = el.excelLink, rows = (link.keys && link.keys.rows) || [];
    if (wanted === 'position') {
      var bound = identityBoundRules(el);
      if (bound.length) return 'des règles de mise en forme conditionnelle sont liées à l' + "'" + 'identité des lignes (' + bound.length + ') : elles suivraient la position et non plus l' + "'" + 'identité. Supprimez-les d' + "'" + 'abord (menu Mise en forme conditionnelle), puis repassez en mode par position.';
      return null;
    }
    if (!uniqueIds(rows.map(function (p) { return p[0]; }))) return 'des libellés de lignes sont identiques ou vides : le mode par libellé unique ne peut pas les distinguer. Rendez-les uniques dans Excel, puis actualisez.';
    return null;
  }
  function match(oldPairs, newIds, what) {
    var oldIds = oldPairs.map(function (p) { return p[0]; });
    var unique = uniqueIds;
    var map = {};
    if (unique(oldIds) && unique(newIds)) { oldPairs.forEach(function (p) { map[p[0]] = p[1]; }); return { map: map, mode: 'identity' }; }
    if (oldIds.length === newIds.length && oldIds.every(function (x, i) { return x === newIds[i]; })) {
      var count = {}, dups = [];
      newIds.forEach(function (x) { count[x] = (count[x] || 0) + 1; });
      Object.keys(count).forEach(function (x) { if (count[x] > 1 || !x) dups.push((x || '(vide)') + (count[x] > 1 ? ' ×' + count[x] : '')); });
      return { positional: oldPairs.map(function (p) { return p[1]; }), mode: 'sequence', dups: dups };
    }
    return { error: what + ' ambiguës (libellés vides ou en double) et modifiées dans Excel : actualisation refusée pour ne transférer aucune mise en forme vers un autre élément. ' +
      'Rendez les libellés uniques dans Excel, ou passez cette liaison en identification « par position » (Modifier l\'automatisation), ou supprimez puis recréez l\'automatisation.' };
  }
  function compareTable(el, link, obj, opts) {
    var c = el.content, res = { values: [], rowsAdded: [], rowsRemoved: [], colsAdded: [], colsRemoved: [], headers: [], reordered: false, notes: [] };
    var byHeader = !!(opts && opts.byHeader);
    var colPairs = byHeader ? c.columns.map(function (col) { return [col.header, col.columnKey]; }) : (link.keys.columns || []);
    var newColIds = obj.columns.map(function (x) { return byHeader ? x.header : x.id; });
    var posMode = isPositionMode(link);
    // Mode par position : colonnes toujours suivies par identifiant Excel (ou en-tête) quand il est unique ; par position seulement s'il ne l'est pas.
    var cm = posMode && !(uniqueIds(colPairs.map(function (p) { return p[0]; })) && uniqueIds(newColIds)) ? matchByPosition(colPairs, newColIds) : match(colPairs, newColIds, 'Colonnes');
    if (cm.error) return { error: cm.error };
    var firstOld = colPairs.filter(function (p) { return p[1] === c.columns[0].columnKey; })[0];
    if (firstOld && firstOld[0] !== newColIds[0] && cm.mode === 'identity') {
      return { error: 'La 1re colonne (libellés des lignes) n\'est plus la même dans Excel (« ' + firstOld[0] + ' » → « ' + newColIds[0] + ' ») : actualisation refusée pour ne pas mélanger les lignes.' };
    }
    var hadHeader = !!link.keys.headerRow, hasHeader = !!obj.headerCells;
    if (hadHeader !== hasHeader) return { error: 'Ligne d\'en-tête ' + (hasHeader ? 'ajoutée' : 'retirée') + ' dans Excel : structure incompatible. Supprimez puis recréez l\'automatisation.' };
    var rowPairs = (link.keys.rows || []).filter(function (p) { return c.rows.some(function (r) { return r.rowKey === p[1]; }); });
    var newLabels = obj.rows.map(function (r) { return r.label; });
    var rm = posMode ? matchByPosition(rowPairs, newLabels) : match(rowPairs, newLabels, 'Lignes');
    if (rm.error) return { error: rm.error };
    var colKey = newColIds.map(function (id, i) { return cm.map ? (Object.prototype.hasOwnProperty.call(cm.map, id) ? cm.map[id] : null) : cm.positional[i]; });
    var rowKey = newLabels.map(function (lb, i) { return rm.map ? (Object.prototype.hasOwnProperty.call(rm.map, lb) ? rm.map[lb] : null) : rm.positional[i]; });
    var scaleErr = null;
    colKey.forEach(function (ck, i) {
      if (!ck || scaleErr) return;
      scaleErr = scaleProblem(obj.columns[i].header || obj.columns[i].id, oldScale(link, ck), sourceScale(obj, i));
      if (!scaleErr && legacyUnknownScale(el, ck, oldScale(link, ck), obj.columns[i].scale)) scaleErr = 'Convention numérique initiale de « ' + (obj.columns[i].header || obj.columns[i].id) + ' » inconnue (colonne liée alors qu\'elle ne contenait que des erreurs, sans convention enregistrée) : actualisation refusée par prudence (risque d\'erreur × 100). Supprimez puis recréez l\'automatisation.';
      if (isMixed(oldScale(link, ck)) || isMixed(obj.columns[i].scale)) res.mixed = true;
    });
    if (scaleErr) return { error: scaleErr };
    var keptCols = colKey.filter(Boolean), keptRows = rowKey.filter(Boolean);
    colPairs.forEach(function (p) { if (keptCols.indexOf(p[1]) === -1) res.colsRemoved.push(p[0]); });
    rowPairs.forEach(function (p) { if (keptRows.indexOf(p[1]) === -1) res.rowsRemoved.push(p[0] || '(sans libellé)'); });
    obj.columns.forEach(function (x, i) { if (!colKey[i]) res.colsAdded.push(x.header || x.id); });
    obj.rows.forEach(function (r, i) { if (!rowKey[i]) res.rowsAdded.push(r.label || '(sans libellé)'); });
    var oldColOrder = c.columns.map(function (x) { return x.columnKey; }).filter(function (k) { return keptCols.indexOf(k) !== -1; });
    // P10-18 D3 : ordre de la SOURCE = excelLink.keys.rows (ordre d'Excel à la dernière actualisation réussie), jamais l'ordre
    // visuel (trié) du tableau ; la présence d'un tri automatique n'efface aucune comparaison.
    res.sourceReordered = orderChanged(rowPairs.map(function (p) { return p[1]; }), rowKey);
    res.reordered = res.sourceReordered || oldColOrder.join() !== keptCols.join();
    // Signature des données de l'objet Excel identique à la dernière actualisation réussie : source STRICTEMENT inchangée
    res.sourceUnchanged = !!(link.lastRefresh && obj.signature && link.lastRefresh.signature === obj.signature);
    var rowsByKey = {};
    c.rows.forEach(function (r) { rowsByKey[r.rowKey] = r; });
    var heads = {};
    c.columns.forEach(function (x) { heads[x.columnKey] = x.header; });
    if (hasHeader) {
      var hr = rowsByKey[link.keys.headerRow];
      obj.headerCells.forEach(function (cell, i) {
        var k = colKey[i];
        if (!k || !hr) return;
        var before = hr.cells[k] ? hr.cells[k].value : '', after = cellValue(cell);
        if (!sameValue(before, after)) res.headers.push({ where: 'En-tête', before: before, after: after });
      });
    }
    obj.rows.forEach(function (r, i) {
      var rk = rowKey[i];
      if (!rk) return;
      r.cells.forEach(function (cell, j) {
        var ck = colKey[j];
        if (!ck) return;
        var before = rowsByKey[rk].cells[ck] ? rowsByKey[rk].cells[ck].value : '', after = cellValue(cell);
        if (!sameValue(before, after)) res.values.push({ where: (r.label || 'Ligne ' + (i + 1)) + ' / ' + (obj.columns[j].header || heads[ck]), before: before, after: after });
      });
    });
    // P10-18 D5 : libellés non uniques mais objet Excel identique (signature) à la dernière actualisation : la séquence lue est
    // exactement celle d'excelLink.keys (même source, même ordre) → correspondance démontrée ; les écarts sont des
    // modifications faites dans Trame, remplacées par Excel. Source modifiée : protection inchangée (refus si changement).
    [[rm, 'Lignes'], [cm, 'Colonnes']].forEach(function (x) {
      if (x[0].mode !== 'sequence') return;
      if (res.sourceUnchanged) res.notes.push(x[1] + ' aux libellés non uniques (' + x[0].dups.join(', ') + ') : objet Excel identique à la dernière actualisation (empreinte des données), correspondance par position démontrée.');
      else positional(res, x[1], x[0].dups);
    });
    if (posMode) {   // D5 : tout changement de dimensions exige une confirmation explicite ; le lieu d'une insertion / suppression n'est jamais affirmé
      res.positionMode = true;
      var dr = rm.before !== rm.after, dc = colPairs.length !== newColIds.length;   // V211 (D5) : tout changement du nombre de colonnes, quel que soit le suivi des colonnes (identifiant ou position)
      res.dims = { rows: [rm.before, rm.after], cols: [colPairs.length, newColIds.length] };
      if (dr || dc) {
        res.needsConfirm = true;
        var what = (dr ? 'lignes : ' + rm.before + ' → ' + rm.after : '') + (dr && dc ? ' ; ' : '') + (dc ? 'colonnes : ' + colPairs.length + ' → ' + newColIds.length : '');
        res.confirmText = 'Dimensions modifiées dans Excel (' + what + '). En mode « par position », Trame ne peut pas savoir où des lignes ou colonnes ont été insérées, supprimées ou déplacées : ' +
          'les valeurs sont remplacées position par position et les mises en forme restent attachées aux positions. Vérifiez la comparaison, puis cochez pour confirmer.';
        res.notes.push(res.confirmText);
      }
    }
    res.plan = { colKey: colKey, rowKey: rowKey, colIds: newColIds };
    res.typeChanges = retypedStyles(el, obj, res.plan).changes;   // D15 : changement de type Excel même à valeur affichée identique
    expectedOrder(el, obj, res);
    finish(res);
    if (res.changed && res.sourceUnchanged) res.summary += ' · classeur Excel inchangé : modifications faites dans Trame, remplacées par Excel';
    return res;
  }
  /** P10-18 D3 : ordre que Trame affichera après l'actualisation (ordre d'Excel, ou tri automatique appliqué aux valeurs
      d'Excel) comparé à l'ordre visuel actuel ; règle inexécutable signalée (res.sortIssue), jamais une permutation. */
  function expectedOrder(el, obj, res) {
    var TS = DM.workspace && DM.workspace.tableSort, c = el.content, plan = res.plan, link = el.excelLink;
    var byKey = {}, sim = clone(el), head = link.keys.headerRow;
    c.rows.forEach(function (r) { byKey[r.rowKey] = r; });
    var rows = head && byKey[head] ? [clone(byKey[head])] : [];
    obj.rows.forEach(function (r, i) {
      var k = plan.rowKey[i], row = k && byKey[k] ? clone(byKey[k]) : { rowKey: '\u0000nouvelle' + i, cells: {} };
      plan.colKey.forEach(function (ck, j) { if (ck) row.cells[ck] = { value: cellValue(r.cells[j]), bindingId: null }; });
      rows.push(row);
    });
    sim.content.rows = rows;
    sim.style.cellStyles = retypedStyles(el, obj, plan).styles;   // D15 : mêmes règles de typage que l'application réelle
    var order = rows.map(function (r) { return r.rowKey; }), auto = TS ? TS.autoRule(el) : null;
    if (auto) {
      var p = c.columns.some(function (x) { return x.columnKey === auto.columnKey; }) && plan.colKey.indexOf(auto.columnKey) !== -1
        ? TS.plan(sim, auto.direction, auto.columnKey) : { ok: false, message: 'la colonne de tri n’existe plus (supprimée dans Excel).' };
      if (p.ok) order = p.element.content.rows.map(function (r) { return r.rowKey; });
      else { res.sortIssue = p.message.replace(/^Tri refusé : /, '').replace(/\s*Aucune donnée modifiée\.?/, ''); res.notes.push('Tri automatique non applicable : ' + res.sortIssue); }
    }
    var now = c.rows.map(function (r) { return r.rowKey; });
    res.localReordered = order.filter(function (k) { return now.indexOf(k) !== -1; }).join('|') !== now.filter(function (k) { return order.indexOf(k) !== -1; }).join('|');
    if (res.localReordered) res.reordered = true;
  }
  /** Identités non distinctes (libellés vides ou en double), même ordre : association par POSITION, signalée comme non
      vérifiable — un échange de ces éléments dans Excel serait indétectable ; la validation n'est jamais cochée d'office. */
  function positional(res, what, dups) {
    res.positional = true;
    res.notes.push(what + ' aux libellés non uniques (' + dups.join(', ') + ') : associées par position, ordre inchangé. Leur identité ne peut pas être vérifiée : ' +
      'si Excel a échangé ces éléments, leurs valeurs et leur mise en forme Trame ne correspondraient plus. Vérifiez avant de valider.');
  }
  /** Compare les VRAIES séquences de points (sans clé unique par abscisse) : abscisses, ordonnées, valeurs manquantes
      (null ≠ 0), doublons, ordre, ajouts et suppressions. { n : points différents, xn : abscisses différentes, first }. */
  function pointsDiff(a, b) {
    a = a || []; b = b || [];
    var n = 0, xn = 0, first = null, len = Math.max(a.length, b.length);
    for (var i = 0; i < len; i += 1) {
      var p = a[i], q = b[i], dx = false, dy = false;
      if (!p || !q) { n += 1; if (!first) first = { index: i, before: p || null, after: q || null }; continue; }
      dx = !sameValue(p.x, q.x); dy = !sameValue(p.y === undefined ? null : p.y, q.y === undefined ? null : q.y);
      if (dx || dy) { n += 1; if (dx) xn += 1; if (!first) first = { index: i, before: p, after: q }; }
    }
    return { n: n, xn: xn, first: first };
  }
  function pointText(p) { return p ? '(' + show(p.x) + ' ; ' + show(p.y) + ')' : '(absent)'; }
  function orderChanged(oldKeys, newKeys) {
    var kept = oldKeys.filter(function (k) { return newKeys.indexOf(k) !== -1; }), now = newKeys.filter(function (k) { return k && oldKeys.indexOf(k) !== -1; });
    return kept.join('|') !== now.join('|');
  }
  function compareChart(el, link, obj) {
    var c = el.content, res = { values: [], seriesAdded: [], seriesRemoved: [], categories: null, notes: [] };
    if (isPie(c.chartType) !== isPie(obj.chartType)) return { error: 'Le type du graphique Excel a changé (' + (isPie(obj.chartType) ? 'camembert' : 'courbes ou histogrammes') + ') : incompatible avec l\'objet Trame. Supprimez puis recréez l\'automatisation.' };
    if (isPie(obj.chartType)) {
      var pairs = (link.keys.slices || []).filter(function (p) { return c.slices.some(function (s) { return s.sliceKey === p[1]; }); });
      var labels = obj.slices.map(function (p) { return p.label; });
      var m = match(pairs, labels, 'Parts');
      if (m.error) return { error: m.error };
      if (m.mode === 'sequence') positional(res, 'Parts', m.dups);
      var perr = scaleProblem('parts du camembert', oldScale(link, 'slices'), obj.scale) || scaleProblem('libellés des parts', oldScale(link, 'slices:x'), obj.xscale);
      if (perr) return { error: perr };
      if (isMixed(oldScale(link, 'slices')) || isMixed(obj.scale) || isMixed(oldScale(link, 'slices:x')) || isMixed(obj.xscale)) res.mixed = true;
      var key = labels.map(function (lb, i) { return m.map ? (Object.prototype.hasOwnProperty.call(m.map, lb) ? m.map[lb] : null) : m.positional[i]; });
      var byKey = {};
      c.slices.forEach(function (s) { byKey[s.sliceKey] = s; });
      pairs.forEach(function (p) { if (key.indexOf(p[1]) === -1) res.seriesRemoved.push(p[0]); });
      obj.slices.forEach(function (p, i) {
        if (!key[i]) { res.seriesAdded.push(p.label); return; }
        if (!sameValue(byKey[key[i]].value, p.value)) res.values.push({ where: p.label, before: byKey[key[i]].value, after: p.value });
      });
      res.reordered = orderChanged(pairs.map(function (p) { return p[1]; }), key);
      res.plan = { sliceKey: key };
      return finish(res);
    }
    var sp = (link.keys.series || []).filter(function (p) { return c.series.some(function (s) { return s.seriesKey === p[1]; }); });
    var names = obj.series.map(function (s) { return s.name; });
    var ms = match(sp, names, 'Séries');
    if (ms.error) return { error: ms.error };
    if (ms.mode === 'sequence') positional(res, 'Séries', ms.dups);
    var skey = names.map(function (nm, i) { return ms.map ? (Object.prototype.hasOwnProperty.call(ms.map, nm) ? ms.map[nm] : null) : ms.positional[i]; });
    var sByKey = {};
    c.series.forEach(function (s) { sByKey[s.seriesKey] = s; });
    var serr = null;
    skey.forEach(function (sk, i) {
      if (!sk || serr) return;
      serr = scaleProblem(obj.series[i].name, oldScale(link, sk), obj.series[i].scale) || scaleProblem(obj.series[i].name + ' (abscisses)', oldScale(link, sk + ':x'), obj.series[i].xscale);
      if ([oldScale(link, sk), obj.series[i].scale, oldScale(link, sk + ':x'), obj.series[i].xscale].some(isMixed)) res.mixed = true;
    });
    if (serr) return { error: serr };
    sp.forEach(function (p) { if (skey.indexOf(p[1]) === -1) res.seriesRemoved.push(p[0]); });
    var xChanged = null;
    obj.series.forEach(function (s, i) {
      if (!skey[i]) { res.seriesAdded.push(s.name); return; }
      var old = sByKey[skey[i]].cachedPoints || [], d = pointsDiff(old, s.points);
      if (d.n) {
        res.values.push({ where: s.name + ' (point ' + (d.first.index + 1) + ')', before: pointText(d.first.before) + ' · ' + old.length + ' points',
          after: pointText(d.first.after) + ' · ' + d.n + ' point(s) différent(s), ' + s.points.length + ' points' });
        if (d.xn || old.length !== s.points.length) xChanged = xChanged || { before: old.length, after: s.points.length, first: s.points.length ? String(s.points[0].x) : null, last: s.points.length ? String(s.points[s.points.length - 1].x) : null };
      }
    });
    if (xChanged) res.categories = xChanged;
    res.reordered = orderChanged(sp.map(function (p) { return p[1]; }), skey);
    if (c.xKind !== obj.xKind) res.notes.push('Axe horizontal : ' + c.xKind + ' → ' + obj.xKind + '.');
    res.plan = { seriesKey: skey };
    return finish(res);
  }
  function finish(res) {
    var parts = [];
    var nv = (res.values || []).length + (res.headers || []).length;
    if (nv) parts.push(nv + ' valeur' + (nv > 1 ? 's' : '') + ' modifiée' + (nv > 1 ? 's' : ''));
    [['rowsAdded', 'ligne ajoutée', 'lignes ajoutées'], ['rowsRemoved', 'ligne supprimée', 'lignes supprimées'], ['colsAdded', 'colonne ajoutée', 'colonnes ajoutées'],
      ['colsRemoved', 'colonne supprimée', 'colonnes supprimées'], ['seriesAdded', 'série ou part ajoutée', 'séries ou parts ajoutées'], ['seriesRemoved', 'série ou part supprimée', 'séries ou parts supprimées']].forEach(function (d) {
      var n = (res[d[0]] || []).length;
      if (n) parts.push(n + ' ' + (n > 1 ? d[2] : d[1]));
    });
    if ((res.typeChanges || []).length) parts.push(res.typeChanges.length + ' type' + (res.typeChanges.length > 1 ? 's' : '') + ' de cellule modifié' + (res.typeChanges.length > 1 ? 's' : '') + ' (date / texte / nombre)');
    if (res.categories) parts.push('catégories ou dates modifiées' + (res.categories.before !== res.categories.after ? ' (' + res.categories.before + ' → ' + res.categories.after + ' points)' : ''));
    if (res.reordered) parts.push(res.localReordered && !res.sourceReordered ? 'ordre du tableau à rétablir (ordre d’Excel ou tri automatique)' : 'ordre modifié');
    res.changed = parts.length > 0;
    res.summary = parts.length ? parts.join(' · ') : 'Aucun changement';
    if (res.positional && res.changed) res.summary += ' · identité par position non vérifiable';
    return res;
  }
  function compare(el, link, obj, opts) {
    if (!obj || obj.type !== el.kind) return { error: 'L\'objet Excel n\'est plus du même type (' + KIND_LABEL[el.kind] + ' attendu).' };
    var r = el.kind === 'table' ? compareTable(el, link, obj, opts) : compareChart(el, link, obj);
    // 10.2 : identités ambiguës (libellés vides ou en double) ET données modifiées : la correspondance avec les styles personnalisés
    // ne peut pas être établie -> refus de l'objet, dernières données valides conservées (jamais d'actualisation automatique).
    if (!r.error && r.mixed && r.changed) {   // D2.3 : conventions mixtes, correspondance des conventions individuelles non démontrable
      return { error: 'Conventions numériques mixtes (pourcentage et nombre dans la même colonne ou série) et données modifiées dans Excel : la correspondance cellule par cellule des conventions n\'est pas démontrable, actualisation refusée (risque d\'erreur × 100). Dernières données conservées. Uniformisez le format dans Excel, ou supprimez puis recréez l\'automatisation.' };
    }
    if (!r.error && r.positional && r.changed) {
      return { error: 'Identités ambiguës (libellés vides ou en double) et données modifiées dans Excel : ' +
        'l\'identité n\'est pas garantie, actualisation refusée pour ne transférer aucune mise en forme vers un autre élément. Dernières données conservées. ' +
        'Rendez les libellés uniques dans Excel, ou passez cette liaison en identification « par position » (Modifier l\'automatisation), ou supprimez puis recréez l\'automatisation.' };
    }
    // P12-33 : Cadre fixe : impossibilité reconnue ICI, avant toute validation (contrôle, aperçu, Modifier, agent) : objet refusé en entier.
    if (!r.error && r.changed && el.kind === 'table' && el.fixedFrame === true) {
      var R = DM.workspace && DM.workspace.render, sz = opts && opts.size || (R && R.slideSize ? R.slideSize() : C.SLIDE), no = applyTable(el, obj, r.plan, sz).refusal;
      if (no) return { error: no + ' Données Excel NON appliquées : le tableau affiche toujours les valeurs de la dernière actualisation réussie.' };
    }
    return r;
  }

  /* --- application : données remplacées, personnalisations conservées ---------------------------------------------- */
  function neighbor(list, i, kept) {
    for (var d = 1; d < list.length; d += 1) {
      if (i - d >= 0 && kept(list[i - d])) return list[i - d];
      if (i + d < list.length && kept(list[i + d])) return list[i + d];
    }
    return null;
  }
  function applyTable(el, obj, plan, size) {
    var out = clone(el), c = out.content, st = out.style || {};
    var used = {};
    c.columns.forEach(function (x) { used[x.columnKey] = true; });
    c.rows.forEach(function (r) { used[r.rowKey] = true; });
    var oldW = el.layout.width * size.widthPt, oldH = el.layout.height * size.heightPt;
    var n = el.content.columns.length;
    var absW = {};
    el.content.columns.forEach(function (x) {
      var cs = (st.columnStyles || {})[x.columnKey] || {};
      absW[x.columnKey] = typeof cs.widthRatio === 'number' ? cs.widthRatio * oldW : oldW / n;
    });
    var rs = st.rowStyles || {}, known = 0, unknown = 0;
    el.content.rows.forEach(function (r) { if (rs[r.rowKey] && typeof rs[r.rowKey].heightPt === 'number') known += rs[r.rowKey].heightPt; else unknown += 1; });
    var share = unknown ? Math.max(4, (oldH - known) / unknown) : 0;
    var absH = {};
    el.content.rows.forEach(function (r) { absH[r.rowKey] = rs[r.rowKey] && typeof rs[r.rowKey].heightPt === 'number' ? rs[r.rowKey].heightPt : share; });
    // colonnes : ordre d'Excel ; conservées = même clé (styles gardés) ; nouvelles = style de la voisine, format des données
    var colKeys = plan.colKey.map(function (k) { return k || freeKey('c', used); });
    var isNewCol = plan.colKey.map(function (k) { return !k; });
    var headers = {};
    el.content.columns.forEach(function (x) { headers[x.columnKey] = x.header; });
    c.columns = colKeys.map(function (k, i) { return { columnKey: k, header: obj.columns[i].header || headers[k] || '' }; });
    var colStyles = {};
    colKeys.forEach(function (k, i) {
      if (!isNewCol[i]) {
        colStyles[k] = (st.columnStyles || {})[k] || { align: 'left', widthRatio: null, format: { kind: 'text', decimals: 0, currency: null } };
        // D10 : vraies dates d'Excel dans une colonne importée en texte (avant le correctif) : type date rétabli
        if ((!colStyles[k].format || colStyles[k].format.kind === 'text') && onlyDates(obj.rows.map(function (r) { return r.cells[i]; }))) {
          colStyles[k] = Object.assign(clone(colStyles[k]), { format: clone(DATE_FORMAT) });
        }
        return;
      }
      var nb = neighbor(colKeys, i, function (x) { return !isNewCol[colKeys.indexOf(x)]; });
      var base = nb ? clone((st.columnStyles || {})[nb] || {}) : { align: 'right' };
      base.format = tableFormat(obj.rows.map(function (r) { return r.cells[i]; }));
      if (base.format.kind === 'text') base.align = 'left';
      colStyles[k] = base;
      absW[k] = nb ? absW[nb] : (obj.columns[i].widthPt || 48);
    });
    // lignes : en-tête puis lignes d'Excel ; conservées = même clé ; nouvelles = style de la voisine (hauteur comprise)
    var head = obj.headerCells ? [{ key: (out.excelLink.keys.headerRow || freeKey('r', used)), header: true, cells: obj.headerCells, isNew: false }] : [];
    var body = obj.rows.map(function (r, i) { return { key: plan.rowKey[i] || freeKey('r', used), cells: r.cells, label: r.label, isNew: !plan.rowKey[i] }; });
    var all = head.concat(body);
    var rowStyles = {}, cellStyles = {};
    var oldCells = st.cellStyles || {};
    all.forEach(function (r, i) {
      var srcRow = r.key;
      if (r.isNew) {
        var nb = neighbor(all, i, function (x) { return !x.isNew && !x.header; });
        srcRow = nb ? nb.key : null;
        absH[r.key] = srcRow ? absH[srcRow] : 15;
      }
      if (srcRow && rs[srcRow]) rowStyles[r.key] = clone(rs[srcRow]);
      colKeys.forEach(function (k, j) {
        var srcCol = isNewCol[j] ? neighbor(colKeys, j, function (x) { return !isNewCol[colKeys.indexOf(x)]; }) : k;
        var from = srcRow && srcCol && oldCells[srcRow] && oldCells[srcRow][srcCol];
        if (from) {
          var copy = clone(from);
          if (isNewCol[j] && copy.format) delete copy.format;   // format d'une nouvelle colonne : celui de ses données
          if (Object.keys(copy).length) (cellStyles[r.key] = cellStyles[r.key] || {})[k] = copy;
        }
        if (!r.header) retype(cellStyles, r.key, k, r.cells[j], colStyles[k].format);   // D13 : types Excel de cette lecture
      });
    });
    c.rows = all.map(function (r) {
      var cells = {};
      colKeys.forEach(function (k, j) { cells[k] = { value: cellValue(r.cells[j]), bindingId: null }; });
      return { rowKey: r.key, cells: cells };
    });
    // largeurs et hauteurs ABSOLUES conservées : le cadre grandit (ou se réduit) de ce qui est ajouté (ou retiré)
    var newW = colKeys.reduce(function (s, k) { return s + absW[k]; }, 0);
    colKeys.forEach(function (k) { colStyles[k].widthRatio = Math.round(absW[k] / newW * 10000) / 10000; });
    var newH = all.reduce(function (s, r) { return s + absH[r.key]; }, 0);
    st.columnStyles = colStyles;
    if (Object.keys(rowStyles).length) st.rowStyles = rowStyles; else delete st.rowStyles;
    if (Object.keys(cellStyles).length) st.cellStyles = cellStyles; else delete st.cellStyles;
    // fusions Trame conservées seulement si leur zone est inchangée et vide hors de l'origine
    var notes = [];
    if (Array.isArray(c.merges)) {
      var rowsOrder = c.rows.map(function (r) { return r.rowKey; });
      c.merges = c.merges.filter(function (m) {
        var r0 = rowsOrder.indexOf(m.rowKey), c0 = colKeys.indexOf(m.columnKey);
        if (r0 === -1 || c0 === -1 || r0 + m.rowSpan > rowsOrder.length || c0 + m.colSpan > colKeys.length) { notes.push('fusion retirée'); return false; }
        for (var dr = 0; dr < m.rowSpan; dr += 1) {
          for (var dc = 0; dc < m.colSpan; dc += 1) {
            if (!dr && !dc) continue;
            var rr = c.rows[r0 + dr], v = rr.cells[colKeys[c0 + dc]];
            var wasNew = all[r0 + dr].isNew || isNewCol[c0 + dc];
            if (wasNew || (v && v.value !== '' && v.value !== null)) { notes.push('fusion retirée'); return false; }
          }
        }
        return true;
      });
      if (!c.merges.length) delete c.merges;
    }
    out.layout = clone(el.layout);
    out.layout.width = Math.min(2, Math.round(newW / size.widthPt * 10000) / 10000);
    out.layout.height = Math.min(2, Math.round(newH / size.heightPt * 10000) / 10000);
    var sameShape = !isNewCol.some(Boolean) && !all.some(function (r) { return r.isNew; }) && colKeys.length === n && all.length === el.content.rows.length;
    var refusal = null;
    if (sameShape) keepWidths(el, out);
    if (el.fixedFrame === true) {   // P12-33 : cadre extérieur intact, lignes et colonnes se partagent la place (moteur unique : table-structure.js)
      out.layout = clone(el.layout);
      var fit = inEngine(size, function (S) { return S.fitFixedFrame(el, out, size.heightPt); });
      if (fit && fit.ok) out = fit.element; else if (fit) refusal = fit.message;
    } else if (sameShape) keepFrame(el, out, size);
    else fitToEngine(out, size);   // jamais de texte réduit pour tenir dans le cadre : il grandit
    out.excelLink.keys = { columns: colKeys.map(function (k, i) { return [String(obj.columns[i].id), k]; }),
      rows: body.map(function (r) { return [r.label, r.key]; }), headerRow: head.length ? head[0].key : null };
    out.excelLink.scales = {};
    colKeys.forEach(function (k, i) {
      var sc = sourceScale(obj, i);
      out.excelLink.scales[k] = isNewCol[i] ? (sc || 'none') : keepScale(el.excelLink, k, sc);
    });
    return { element: out, notes: notes, refusal: refusal };
  }
  /** Mêmes colonnes : largeurs relatives de Trame reprises telles quelles (aucun nouvel arrondi d'une actualisation à l'autre). */
  function keepWidths(el, out) {
    out.content.columns.forEach(function (x) {
      var old = ((el.style || {}).columnStyles || {})[x.columnKey];
      if (old && typeof old.widthRatio === 'number') out.style.columnStyles[x.columnKey].widthRatio = old.widthRatio;
    });
  }
  /** Mêmes lignes et mêmes colonnes (valeurs seules, ordre compris) : le cadre, les largeurs et les hauteurs choisis dans Trame sont
      conservés. Seul un texte qui demande PLUS de hauteur qu'avant agrandit le cadre, de la différence (règle P7-20 d'une saisie). */
  function keepFrame(el, out, size) {
    out.layout = clone(el.layout);
    var before = clone(el), byRow = {};
    before.content.rows.forEach(function (r) { byRow[r.rowKey] = r; });
    before.content.rows = out.content.rows.map(function (r) { return byRow[r.rowKey]; });   // ordre d'Excel : même structure
    before.content.columns = clone(out.content.columns);
    if (out.content.merges) before.content.merges = clone(out.content.merges); else delete before.content.merges;
    var grown = inEngine(size, function (S) { return S.fitContentChange(before, out, size.heightPt); });
    if (grown) out.layout = clone(grown.layout);
  }
  function nextColor(used) {
    var palette = C.CHART_PALETTE;
    for (var i = 0; i < palette.length; i += 1) if (used.indexOf(palette[i].toUpperCase()) === -1) return palette[i];
    return C.CHART_OTHER_COLOR;
  }
  function applyChart(el, obj, plan) {
    var out = clone(el), c = out.content, st = out.style;
    var used = {};
    if (isPie(obj.chartType)) {
      (c.slices || []).forEach(function (p) { used[p.sliceKey] = true; });
      var colors = Object.keys(st.sliceStyles || {}).map(function (k) { return String(st.sliceStyles[k].color).toUpperCase(); });
      var keys = plan.sliceKey.map(function (k) { return k || freeKey('p', used); });
      var ss = {};
      c.slices = obj.slices.map(function (p, i) {
        var k = keys[i];
        if (plan.sliceKey[i]) ss[k] = st.sliceStyles[k];
        else { var col = nextColor(colors); colors.push(col.toUpperCase()); ss[k] = { color: col }; }
        return { sliceKey: k, label: p.label, value: p.value, bindingId: null };
      });
      st.sliceStyles = ss;
      out.excelLink.keys = { slices: obj.slices.map(function (p, i) { return [p.label, keys[i]]; }) };
      out.excelLink.scales = { slices: keepScale(el.excelLink, 'slices', obj.scale), 'slices:x': keepScale(el.excelLink, 'slices:x', obj.xscale) };
      return { element: out, notes: [] };
    }
    (c.series || []).forEach(function (s) { used[s.seriesKey] = true; });
    var scolors = Object.keys(st.seriesStyles || {}).map(function (k) { return String(st.seriesStyles[k].color).toUpperCase(); });
    var skeys = plan.seriesKey.map(function (k) { return k || freeKey('s', used); });
    var styles = {};
    c.series = obj.series.map(function (s, i) {
      var k = skeys[i];
      if (plan.seriesKey[i]) styles[k] = st.seriesStyles[k];
      else {
        var base = clone(obj.style.seriesStyles[i]);
        base.color = nextColor(scolors); scolors.push(base.color.toUpperCase());
        styles[k] = base;
        if (base.axis === 'secondary' && !st.axisY2) st.axisY2 = clone(obj.style.axisY2);
      }
      return { seriesKey: k, label: s.name, bindingId: null, cachedPoints: clone(s.points) };
    });
    st.seriesStyles = styles;
    if (c.xKind !== obj.xKind) {
      c.xKind = obj.xKind;
      if (st.axisX && st.axisX.format) st.axisX.format.kind = obj.xKind === 'date' ? 'date' : obj.xKind === 'number' ? 'number' : 'text';
    }
    if (!Object.keys(styles).some(function (k) { return styles[k].axis === 'secondary'; })) delete st.axisY2;
    out.excelLink.keys = { series: obj.series.map(function (s, i) { return [s.name, skeys[i]]; }) };
    out.excelLink.scales = {};
    obj.series.forEach(function (s, i) {
      out.excelLink.scales[skeys[i]] = plan.seriesKey[i] ? keepScale(el.excelLink, skeys[i], s.scale) : (s.scale || 'none');
      out.excelLink.scales[skeys[i] + ':x'] = plan.seriesKey[i] ? keepScale(el.excelLink, skeys[i] + ':x', s.xscale) : (s.xscale || 'none');
    });
    return { element: out, notes: [] };
  }
  /* P10-18 (arbitrage 2C) : après une actualisation RÉUSSIE, l'ordre d'Excel devient la nouvelle base de « Annuler le tri » ;
     tri automatique actif → réappliqué par le moteur unique (tableSort.plan) sur les nouvelles valeurs, dans la même
     transaction. Règle inexécutable (colonne disparue, types mélangés…) : données d'Excel appliquées dans l'ordre d'Excel,
     tri non appliqué et signalé (jamais d'échec de l'actualisation à cause du tri). */
  function sortAfterRefresh(r) {
    var TS = DM.workspace && DM.workspace.tableSort, e = r.element, s = e.content.sort;
    if (!TS || !s) return r;
    delete s.originalOrder; delete s.last;
    if (!Object.keys(s).length) delete e.content.sort;
    var auto = TS.autoRule(e);
    if (!auto) return r;
    var p = e.content.columns.some(function (x) { return x.columnKey === auto.columnKey; }) ? TS.plan(e, auto.direction, auto.columnKey)
      : { ok: false, message: 'la colonne de tri n’existe plus (supprimée dans Excel).' };
    if (!p.ok) {   // D3 / D4 : données d'Excel appliquées (identités vérifiées), ordre d'Excel, aucune permutation
      r.notes.push('Tri automatique non appliqué (données d’Excel appliquées dans l’ordre d’Excel, règle conservée) : ' +
        p.message.replace(/^Tri refusé : /, '').replace(/\s*Aucune donnée modifiée\.?/, ''));
      return r;
    }
    r.element = p.element;
    return r;
  }
  /** P10-18 D4 : avertissements RÉELS d'une actualisation (fusions retirées regroupées, tri automatique, autres tels quels). */
  function refreshNotes(notes) {
    var merges = notes.filter(function (n) { return n === 'fusion retirée'; }).length;
    return (merges ? [merges + ' fusion' + (merges > 1 ? 's' : '') + ' de cellules retirée' + (merges > 1 ? 's' : '') + ' : leur zone a changé.'] : [])
      .concat(notes.filter(function (n) { return n !== 'fusion retirée'; }));
  }
  /** Objet après actualisation (pur) : données d'Excel, styles Trame conservés, liaison et dernière actualisation à jour. */
  function apply(el, obj, cmp, meta, size) {
    var r = el.kind === 'table' ? sortAfterRefresh(applyTable(el, obj, cmp.plan, size)) : applyChart(el, obj, cmp.plan);
    var link = r.element.excelLink;
    if (meta.source) link.source = { root: meta.source.root, path: meta.source.path, sheet: obj.sheet, objectType: obj.objectType, objectName: obj.name, scope: obj.scope || null };
    if (meta.name) link.name = meta.name;
    link.lastRefresh = { at: nowIso(), sha256: meta.sha256, signature: obj.signature };
    return r;
  }
  /** Avertissements de placement après agrandissement : débordement de la slide, chevauchement nouveau. */
  function placement(slide, before, after) {
    var out = [], l = after.layout;
    if (l.x + l.width > 1.0001 || l.y + l.height > 1.0001) out.push('« ' + after.excelLink.name + ' » dépasse maintenant de la slide : redimensionnez-le ou déplacez-le.');
    function hit(a, b) { return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height; }
    var others = (slide.elements || []).filter(function (e) { return e.elementId !== after.elementId && e.layout && !hit(before.layout, e.layout) && hit(l, e.layout); });
    if (others.length) out.push('« ' + after.excelLink.name + ' » chevauche maintenant ' + others.length + ' autre' + (others.length > 1 ? 's objets' : ' objet') + ' de la slide.');
    return out;
  }

  /* --- statuts (moteur de statuts existant : ok, warning, error, pending, neutral ; mémoire seulement) ------------- */
  function elementSig(e) { return JSON.stringify(e); }
  function setCheck(e, status, message, extra) {
    checks[e.excelLink.automationId] = Object.assign({ status: status, message: message, at: nowIso(), sig: dataSig(e) + JSON.stringify(e.excelLink) }, extra || {});
  }
  function statusOf(e) {
    var k = e.excelLink && checks[e.excelLink.automationId];
    if (!k || k.sig !== dataSig(e) + JSON.stringify(e.excelLink)) {
      return { status: 'neutral', message: 'Source non vérifiée depuis l\'ouverture ou depuis la dernière modification : ouvrez Automatisation spéciale pour la contrôler.', checkedAt: null };
    }
    return { status: k.status, message: k.message, checkedAt: k.at };
  }
  /** P9-09 (préparé, non développé ici) : automatisations Excel du projet avec leur statut réel, sans double comptage. */
  function collect(project) {
    return links(project).map(function (x) {
      var s = statusOf(x.element);
      return { automationId: x.link.automationId, slideId: x.slideId, slideIndex: x.slideIndex, elementId: x.element.elementId, name: x.link.name,
        kind: x.link.kind, source: 'excel', status: s.status, label: STATUS_LABEL[s.status], message: s.message, checkedAt: s.checkedAt,
        lastRefreshAt: x.link.lastRefresh ? x.link.lastRefresh.at : null, file: display(x.link.source), sheet: x.link.source.sheet, object: x.link.source.objectName };
    });
  }

  /** 10.1 : lecture de tous les objets liés à UN classeur, par blocs de MAX_PER_READ (limite du serveur, jamais relevée). Les
      empreintes de tous les blocs doivent être identiques : sinon aucun résultat n'est utilisable (jamais de mélange de versions). */
  var MAX_PER_READ = 50;
  function readGroup(adapter, source, items, request) {
    var chunks = [];
    for (var i = 0; i < items.length; i += MAX_PER_READ) chunks.push(items.slice(i, i + MAX_PER_READ));
    var out = [], sha = null, mixed = false;
    function fail(list, msg) { return list.map(function (x) { return { item: x, ok: false, error: msg, sha256: null, warnings: [] }; }); }
    return chunks.reduce(function (p, chunk) {
      return p.then(function () {
        return Promise.resolve().then(function () { return adapter.lire({ root: source.root, path: source.path }, chunk.map(request)); }).then(function (res) {
          var h = res.empreinte.sha256;
          if (sha === null) sha = h; else if (sha !== h) mixed = true;
          chunk.forEach(function (x, j) {
            var r = res.resultats[j];
            out.push({ item: x, ok: !!(r && r.ok), obj: r && r.ok ? r.objet : null, error: r && !r.ok ? r.erreur : null, sha256: h, warnings: res.avertissements || [] });
          });
        }, function (err) { out = out.concat(fail(chunk, (err && err.message) || 'Classeur indisponible.')); });
      });
    }, Promise.resolve()).then(function () {
      if (mixed) return fail(items, 'Le classeur a été modifié pendant la lecture groupée (versions différentes) : aucun objet n\'est lu, réessayez.');
      return out;
    });
  }
  /** D4 : statut RÉEL d'un objet face à une lecture (jamais forcé au vert) : erreur, modifications à actualiser,
      avertissements du classeur / du lecteur (recalcul, calcul manuel, correspondances ambiguës…), sinon identique. */
  function evaluate(e, obj, warnings, size) {
    var cmp = compare(e, e.excelLink, obj, size ? { size: size } : null);
    if (cmp.error) return { status: 'error', message: cmp.error, cmp: cmp };
    var warn = (warnings || []).concat(obj.warnings || []);
    if (cmp.positional) warn.push('Identités non vérifiables (libellés vides ou en double) : la correspondance avec les personnalisations Trame repose sur la position et n\'est pas garantie.');
    if (cmp.needsConfirm) warn.push('Dimensions modifiées (mode par position) : confirmation explicite requise à l\'actualisation.');
    if (cmp.sortIssue) warn.push('Tri automatique non applicable : ' + cmp.sortIssue);   // P10-18 D3 : même sans changement de valeur
    var more = warn.length ? ' Avertissement : ' + warn.join(' ') : '';
    if (cmp.changed) return { status: 'warning', message: (cmp.sourceUnchanged ? 'Données Trame différentes du classeur Excel (inchangé depuis la dernière actualisation) : ' : 'Modifications détectées dans Excel : ') + cmp.summary + '. Utilisez « Actualiser les modifications ».' + more, cmp: cmp };
    if (warn.length) return { status: 'warning', message: warn.join(' '), cmp: cmp };
    return { status: 'ok', message: 'Données identiques aux valeurs enregistrées dans le classeur Excel (valeurs du fichier, sans recalcul par Trame).', cmp: cmp };
  }
  /** D3 : relecture finale d'une nouvelle source avant d'appliquer « Modifier » (pure : aucune écriture, testable sans navigateur).
      pc = contrôle préalable { obj, res, sig, request } ; env = { lire, find, alive, size }. Résout { ok:false, kind, message }
      (aucune écriture : source changée / supprimée / invalide, objet modifié pendant la lecture, fenêtre fermée) ou { ok:true, out, … }. */
  function verifyEdit(pc, v, env) {
    function refuse(kind, message) { return { ok: false, kind: kind, message: message }; }
    var first = env.find();
    if (!first || elementSig(first.element) !== pc.sig) return Promise.resolve(refuse('stale', 'L\'objet a été modifié depuis le contrôle : rien n\'a été appliqué. Recommencez.'));
    return Promise.resolve().then(function () { return env.lire({ root: pc.res.source.root, path: pc.res.source.path }, [pc.request]); }).then(function (res) {
      if (!env.alive()) return refuse('closed', '');   // fenêtre fermée ou réponse tardive : aucune écriture
      var r = res && res.resultats && res.resultats[0];
      if (!r || !r.ok) return refuse('invalid', 'La nouvelle source est devenue invalide ou indisponible' + (r && r.erreur ? ' : ' + r.erreur : '') + '. Liaison actuelle conservée, rien n\'a été appliqué.');
      if (!res.empreinte || res.empreinte.sha256 !== pc.res.empreinte.sha256 || r.objet.signature !== pc.obj.signature) {
        return refuse('moved', 'La nouvelle source a changé depuis la vérification : rien n\'a été appliqué. Relisez-la avec « Enregistrer ».');
      }
      var now = env.find();
      if (!now || elementSig(now.element) !== pc.sig) return refuse('stale', 'L\'objet a été modifié pendant la relecture : rien n\'a été appliqué. Recommencez.');
      var cmp = compare(now.element, now.element.excelLink, r.objet, { byHeader: true, size: env.size(now.slide.slideId) });
      if (cmp.error) return refuse('incompatible', 'Nouvelle source refusée, liaison actuelle conservée : ' + cmp.error);
      var out = apply(now.element, r.objet, cmp, { name: v.name, source: res.source, sha256: res.empreinte.sha256 }, env.size(now.slide.slideId));
      return { ok: true, out: out, cmp: cmp, now: now, res: res, status: evaluate(out.element, r.objet, res.avertissements || []) };
    }, function (err) {
      if (!env.alive()) return refuse('closed', '');
      return refuse('invalid', 'Nouvelle source refusée, liaison actuelle conservée : ' + ((err && err.message) || 'classeur indisponible.'));
    });
  }

  /* =========================================================================================================
     Interface : page « Automatisation spéciale » (zone du canevas), menus Créer / Modifier, comparaison
     ======================================================================================================== */
  function help(id, label, text) {
    return '<span class="dm-xl-tip"><button type="button" class="dm-xl-tip__btn" aria-label="Aide : ' + esc(label) + '" aria-expanded="false" aria-controls="' + id + '">?</button>' +
      '<span class="dm-xl-tip__pop" id="' + id + '" role="tooltip">' + esc(text) + '</span></span>';
  }
  var TIPS = {
    name: 'Nom affiché dans Trame pour retrouver cette automatisation. Le modifier ne change pas l\'objet Excel.',
    file: 'Chemin du classeur Excel sur le serveur : emplacement autorisé puis dossiers, par exemple « Reporting\\Fonds\\Reporting.xlsx ». Formats .xlsx et .xlsm ; les fichiers proposés sont ceux que Trame peut lire.',
    sheet: 'Onglet du classeur Excel dans lequel se trouve le tableau ou le graphique.',
    object: 'Nom de l\'objet dans Excel, différent de son titre visible. Tableau : sélectionnez-le, onglet « Création de tableau », zone « Nom du tableau » (ou un nom défini dans « Formules › Gestionnaire de noms », 1re ligne = en-têtes). ' +
      'Graphique : sélectionnez-le, puis tapez son nom dans la zone Nom à gauche de la barre de formule (ou « Accueil › Rechercher et sélectionner › Volet Sélection »).'
  };
  var ICON_SVG = {
    table: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 4v16M15 9v11"/></svg>',
    chart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M3 3v18h18"/><path d="m6 16 4-6 4 3 6-8"/></svg>',
    symbol: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><rect x="2.5" y="4.5" width="19" height="15" rx="2"/><path d="M8.5 4.5v15M2.5 10h19M8.5 15h13"/></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>'
  };

  /** Noms par lesquels l'utilisateur peut désigner l'objet (nom affiché, et attribut OOXML s'il diverge). */
  function aliasDe(o) {
    var out = [];
    [o && o.name].concat((o && o.alias) || []).forEach(function (n) { if (n && out.indexOf(n) === -1) out.push(n); });
    return out;
  }
  /** Jeton de lecture : une réponse n'est appliquée que si elle est encore la requête courante. */
  function creerLecture() {
    var st = { files: [], inspected: null, key: null, token: 0, busy: false, error: null, ferme: false };
    function invalider() {
      st.token += 1;
      st.key = null;
      st.inspected = null;
      st.error = null;
      st.busy = false;
    }
    function demarrer(chemin) {
      if (st.ferme) return 0;
      st.token += 1;
      st.key = chemin;
      st.inspected = null;
      st.error = null;
      st.busy = true;
      return st.token;
    }
    function appliquer(jeton, chemin, resultat, erreur) {
      if (st.ferme || !jeton || jeton !== st.token || st.key !== chemin) return false;
      st.busy = false;
      if (erreur) { st.error = erreur; st.inspected = null; }
      else { st.inspected = resultat; st.error = null; }
      return true;
    }
    function fermer() { st.ferme = true; invalider(); }
    return { state: st, invalider: invalider, demarrer: demarrer, appliquer: appliquer, fermer: fermer };
  }

  /**
   * Objet unique du catalogue pour la feuille, le type et le nom saisis.
   * Même plage prouvée (détail identique) : le tableau absorbe le nom défini. Plages différentes ou non
   * comparables : aucun choix, l'ambiguïté est signalée.
   */
  function choisirObjet(objets, sheet, name, kind) {
    sheet = String(sheet || '').trim();
    name = String(name || '').trim();
    var pool = (objets || []).filter(function (o) {
      return o && o.utilisable && o.sheet === sheet && (kind === 'chart' ? o.type === 'chart' : o.type !== 'chart');
    });
    function hit(o, strict) {
      return aliasDe(o).some(function (n) { return strict ? n === name : String(n).toLowerCase() === name.toLowerCase(); });
    }
    var found = pool.filter(function (o) { return hit(o, true); });
    if (!found.length) found = pool.filter(function (o) { return hit(o, false); });
    if (found.length > 1 && kind !== 'chart') {
      var tables = found.filter(function (o) { return o.type === 'table'; });
      var defs = found.filter(function (o) { return o.type === 'name'; });
      var plage = tables.length === 1 ? tables[0].detail : null;
      if (plage && defs.length && tables.length + defs.length === found.length && defs.every(function (n) { return n.detail === plage; })) found = tables;
    }
    if (found.length > 1) {
      var detail = found[0].detail;
      var memePlage = !!detail && found.every(function (o) { return o.detail === detail; });
      if (memePlage) {
        var loc = found.filter(function (o) { return o.scope === sheet; });
        if (loc.length === 1) found = loc;   // même plage seulement : la portée ne choisit pas une autre source
      }
    }
    return found.length === 1 ? found[0] : null;
  }
  /** Contexte d'une validation : classeur, feuille, type, objet et jeton. Un écart rend l'opération périmée. */
  /** Décision d'écriture après l'attente de applyEdit. Aucune mutation si le contexte capturé n'est plus celui du formulaire. */
  function suiteConfirmation(e) {
    if (!e || !e.ouvert) return { ecrire: false, formulaire: false, message: '' };
    var lecture = { ok: true, chemin: e.attendu && e.attendu.chemin, token: 1 };
    if (contextePerime(e.attendu, e.courant, lecture, 1)) return { ecrire: false, formulaire: true, message: 'La sélection a changé pendant la confirmation : rien n\'a été modifié.' };
    if (!e.vrOk) return { ecrire: false, formulaire: true, message: e.erreur || 'Lecture impossible : rien n\'a été modifié.' };
    if (!e.lien || !e.signature) return { ecrire: false, formulaire: true, message: 'La liaison a changé ou a été supprimée pendant la confirmation : rien n\'a été modifié.' };
    if (contextePerime(e.attendu, e.courant, lecture, 1)) return { ecrire: false, formulaire: true, message: 'La sélection a changé pendant la confirmation : rien n\'a été modifié.' };
    return { ecrire: true, formulaire: true, message: '' };
  }

  function contextePerime(attendu, courant, lecture, token) {
    if (!lecture || !attendu || !courant) return true;
    if (lecture.token !== token || lecture.chemin !== attendu.chemin || courant.chemin !== attendu.chemin) return true;
    return courant.sheet !== attendu.sheet || courant.objet !== attendu.objet || courant.kind !== attendu.kind;
  }

  function motifObjet(objets, sheet, name, kind) {
    if (!objets || choisirObjet(objets, sheet, name, kind)) return null;
    sheet = String(sheet || '').trim();
    name = String(name || '').trim();
    if (!name) return null;
    var memes = objets.filter(function (o) { return o.sheet === sheet && aliasDe(o).indexOf(name) !== -1; });
    var mauvais = memes.filter(function (o) { return !o.utilisable; });
    if (mauvais.length && mauvais.length === memes.length) return mauvais[0].motif;
    var pool = (objets || []).filter(function (o) {
      return o.utilisable && o.sheet === sheet && (kind === 'chart' ? o.type === 'chart' : o.type !== 'chart') &&
        aliasDe(o).some(function (n) { return String(n).toLowerCase() === name.toLowerCase(); });
    });
    if (pool.length > 1) return 'plusieurs objets portent ce nom sur cette feuille : renommez-les dans Excel pour n\'en garder qu\'un';
    return null;
  }

  function open(ctx) {
    // P11-37 A : fenêtre modale centrée au premier plan (modèle du Contrôle des automatisations) ; la slide, la sélection et le
    // zoom restent intacts derrière le voile. Les fenêtres Créer / Modifier / Supprimer / Actualiser s'empilent au-dessus.
    var host = ctx.root || ctx.host, destroyed = false, token = 0, openView = null, dialog = null;
    var page = document.createElement('div');
    page.className = 'dm-workspace-overlay dm-xl-page';
    page.setAttribute('data-dm-ui-only', '');
    var box = document.createElement('div');
    box.className = 'dm-workspace-dialog dm-xl-main';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-label', 'Automatisations Excel');
    page.appendChild(box);
    var previousFocus = document.activeElement;
    host.appendChild(page);

    function project() { return ctx.project(); }
    function list() { return links(project()); }

    /* --- contrôle automatique en lecture seule (A10) : un appel par classeur ----------------------------------- */
    function groups(items) {
      var g = {};
      items.forEach(function (x) { var k = sourceKey(x.link.source); (g[k] = g[k] || { source: x.link.source, items: [] }).items.push(x); });
      return Object.keys(g).map(function (k) { return g[k]; });
    }
    function request(x) { var s = x.link.source; return { type: s.objectType, name: s.objectName, sheet: s.sheet, scope: s.scope }; }
    /** Lit les objets (groupés par classeur) : [{ item, ok, obj, error, sha256, warnings }] ; null si dépassé. */
    function readAll(items, onDone) {
      var my = ++token, pending = 0, results = [];
      var gs = groups(items);
      if (!gs.length) { onDone([]); return; }
      gs.forEach(function (g) {
        pending += 1;
        readGroup(ctx.adapter, g.source, g.items, request).then(function (rs) { rs.forEach(function (r) { results.push(r); });         }).then(function () {
          pending -= 1;
          if (pending) return;
          if (!destroyed && my === token) { onDone(results); return; }
          items.forEach(function (x) { var k = checks[x.link.automationId]; if (k && k.status === 'pending') delete checks[x.link.automationId]; });   // réponse tardive : ignorée, aucun « en cours » bloqué
        });
      });
    }
    function judge(r) {
      if (!r.ok) return { status: 'error', message: r.error };
      return evaluate(r.item.element, r.obj, r.warnings, ctx.size(r.item.slideId));
    }
    function checkAll() {
      var items = list();
      items.forEach(function (x) { checks[x.link.automationId] = { status: 'pending', message: 'Contrôle de la source en cours…', at: nowIso(), sig: dataSig(x.element) + JSON.stringify(x.link) }; });
      render();
      if (!ctx.adapter) {
        items.forEach(function (x) { setCheck(x.element, 'error', 'Accès aux classeurs Excel indisponible dans cette page.'); });
        render(); return;
      }
      readAll(items, function (results) {
        results.forEach(function (r) {
          var cur = U.findElement(project(), r.item.element.elementId);
          if (!cur || dataSig(cur.element) !== dataSig(r.item.element) || JSON.stringify(cur.element.excelLink) !== JSON.stringify(r.item.link)) return;   // objet changé entre-temps
          var j = judge(r);
          setCheck(cur.element, j.status, j.message);
        });
        render();
      });
    }

    /* --- rendu de la page ----------------------------------------------------------------------------------- */
    function dot(status) { return '<span class="dm-xl-dot dm-xl-dot--' + status + '" aria-hidden="true"></span>'; }
    function render() {
      if (destroyed) return;
      var items = list(), n = counters(items);
      var html = '<div class="dm-xl-main__head"><h2>Automatisations Excel</h2>' +
        '<button type="button" class="dm-xl-close" data-act="close" title="Fermer Automatisations Excel (Échap)" aria-label="Fermer Automatisations Excel">' + ICON_SVG.close + '</button></div>' +
        '<div class="dm-xl-inner">' +
        '<div class="dm-xl-stats">' +
        stat('Fichiers connectés', n.files, 'Classeurs Excel du serveur') + stat('Tableaux', n.tables, 'Taille dynamique') + stat('Graphiques', n.charts, 'Styles Trame conservés') + '</div>' +
        '<div class="dm-xl-head"><div><h3>Objets importés dans Trame</h3><p>Ils sont liés au classeur, mais gardent leur personnalisation propre.</p></div>' +
        '<div class="dm-xl-head__actions"><button type="button" class="dm-xl-btn dm-xl-btn--primary" data-act="refresh"' + (items.length ? '' : ' disabled') + '>' + ctx.icon('reset', 'dm-workspace-icon--sm') + '<span>Actualiser les modifications</span></button>' +
        '<button type="button" class="dm-xl-btn" data-act="import">' + ctx.icon('plus', 'dm-workspace-icon--sm') + '<span>Importer un objet</span></button></div></div>' +
        '<ul class="dm-xl-cards">' + (items.length ? items.map(card).join('') : '<li class="dm-xl-empty">Aucun objet importé.</li>') + '</ul></div>';
      var scroll = box.querySelector('.dm-xl-inner'), top = scroll ? scroll.scrollTop : 0, focused = document.activeElement && box.contains(document.activeElement) ? document.activeElement.getAttribute('data-act') : null;
      if (['refresh', 'import', 'close'].indexOf(focused) === -1) focused = null;
      box.innerHTML = html;
      scroll = box.querySelector('.dm-xl-inner'); if (scroll) scroll.scrollTop = top;   // défilement interne conservé à chaque rendu
      if (focused && !dialog) { var again = box.querySelector('[data-act="' + focused + '"]:not(:disabled)'); if (again) again.focus(); }
      if (openView) {
        var x = items.filter(function (i) { return i.link.automationId === openView; })[0];
        var slot = box.querySelector('[data-view="' + openView + '"]');
        if (x && slot) slot.appendChild(previewNode(x)); else openView = null;
      }
    }
    function stat(label, value, sub) {
      return '<div class="dm-xl-stat"><span class="dm-xl-stat__label">' + esc(label) + '</span><strong>' + (value < 10 ? '0' : '') + value + '</strong><span class="dm-xl-stat__sub">' + esc(sub) + '</span></div>';
    }
    function card(x) {
      var l = x.link, s = statusOf(x.element), id = l.automationId;
      var chk = checks[id] && checks[id].status !== 'pending' && s.checkedAt ? ' · contrôlé le ' + frStamp(s.checkedAt) : '';
      return '<li class="dm-xl-card" data-id="' + esc(id) + '">' +
        '<div class="dm-xl-card__info"><strong class="dm-xl-card__title">' + esc(l.name) + '</strong>' +
        '<span>' + KIND_LABEL[l.kind] + ' · slide ' + (x.slideIndex + 1) + '</span>' +
        '<span>Dernière actualisation : ' + (l.lastRefresh ? frStamp(l.lastRefresh.at) : '—') + '</span>' +
        '<span>Objet Excel : ' + esc(l.source.objectName) + ' (feuille ' + esc(l.source.sheet) + ')</span>' +
        (l.kind === 'table' ? '<span data-identity="' + (isPositionMode(l) ? 'position' : 'label') + '">Lignes identifiées ' + (isPositionMode(l) ? 'par position' : 'par libellé unique') + '</span>' : '') +
        '<span class="dm-xl-card__file" title="' + esc(display(l.source)) + '">Fichier : ' + esc(display(l.source)) + '</span></div>' +
        '<div class="dm-xl-card__status" role="status">' + dot(s.status) + '<div><strong>' + STATUS_LABEL[s.status] + '</strong><span>' + esc(s.message) + esc(chk) + '</span></div></div>' +
        '<div class="dm-xl-card__actions">' +
        '<button type="button" class="dm-xl-icon" data-act="delete" title="Supprimer l\'automatisation" aria-label="Supprimer l\'automatisation ' + esc(l.name) + '">' + ctx.icon('trash') + '</button>' +
        '<button type="button" class="dm-xl-icon" data-act="edit" title="Modifier l\'automatisation" aria-label="Modifier l\'automatisation ' + esc(l.name) + '">' + ctx.icon('edit') + '</button>' +
        '<button type="button" class="dm-xl-btn dm-xl-btn--view" data-act="view" aria-expanded="' + (openView === id) + '">' + ctx.icon('eye', 'dm-workspace-icon--sm') + '<span>Voir</span></button></div>' +
        (openView === id ? '<div class="dm-xl-card__view" data-view="' + esc(id) + '"></div>' : '') + '</li>';
    }
    /** A12 : aperçu de la slide entière, en lecture seule, objet encadré. */
    function previewNode(x) {
      var slide = U.findSlide(project(), x.slideId);
      var wrap = document.createElement('div');
      wrap.className = 'dm-xl-preview';
      if (!slide) { wrap.textContent = 'Slide introuvable.'; return wrap; }
      var frame = ctx.renderPreview(slide.slide, 640);
      frame.setAttribute('aria-label', 'Aperçu de la slide ' + (x.slideIndex + 1) + ' (lecture seule)');
      var mark = document.createElement('div');
      var l = x.element.layout;
      mark.className = 'dm-xl-preview__mark';
      mark.style.left = (l.x * 100) + '%'; mark.style.top = (l.y * 100) + '%'; mark.style.width = (l.width * 100) + '%'; mark.style.height = (l.height * 100) + '%';
      frame.appendChild(mark);
      wrap.appendChild(frame);
      return wrap;
    }

    page.addEventListener('click', function (e) {
      if (e.target === page) { close(); return; }   // clic sur le voile : fermeture, comme le Contrôle des automatisations
      var b = e.target.closest && e.target.closest('[data-act]');
      if (!b || !page.contains(b) || b.disabled) return;
      var act = b.getAttribute('data-act'), cardNode = b.closest('.dm-xl-card'), id = cardNode && cardNode.getAttribute('data-id');
      var x = id ? list().filter(function (i) { return i.link.automationId === id; })[0] : null;
      if (act === 'close') close();
      else if (act === 'import') openCreate();
      else if (act === 'refresh') openRefresh();
      else if (act === 'view' && x) { openView = openView === id ? null : id; render(); }
      else if (act === 'edit' && x) openEdit(x);
      else if (act === 'delete' && x) openDelete(x);
    });

    /* --- fenêtres (style des POC Créer / Modifier) -------------------------------------------------------------- */
    function modal(html, label) {
      closeDialog();
      var overlay = document.createElement('div');
      overlay.className = 'dm-workspace-overlay dm-xl-overlay';
      overlay.innerHTML = '<div class="dm-xl-window" role="dialog" aria-modal="true" aria-label="' + esc(label) + '">' + html + '</div>';
      document.body.appendChild(overlay);
      var win = overlay.firstChild;
      dialog = { overlay: overlay, win: win };
      win.addEventListener('click', tipClick);
      var first = win.querySelector('input, button:not(.dm-xl-x)');
      if (first) setTimeout(function () { first.focus(); }, 0);
      return win;
    }
    var lectureCourante = null;
    function closeDialog() {
      if (lectureCourante) { lectureCourante.abandon(); lectureCourante = null; }   // réponse encore en vol : ignorée
      if (dialog) { dialog.overlay.remove(); dialog = null; }
    }
    function tipClick(e) {
      var b = e.target.closest && e.target.closest('.dm-xl-tip__btn');
      var tips = dialog ? dialog.win.querySelectorAll('.dm-xl-tip') : [];
      Array.prototype.forEach.call(tips, function (t) { if (!b || t !== b.parentNode) { t.classList.remove('dm-xl-tip--open'); t.firstChild.setAttribute('aria-expanded', 'false'); } });
      if (b) { var open = !b.parentNode.classList.contains('dm-xl-tip--open'); b.parentNode.classList.toggle('dm-xl-tip--open', open); b.setAttribute('aria-expanded', String(open)); e.preventDefault(); }
    }
    function header(title, subtitle) {
      return '<div class="dm-xl-window__head"><div class="dm-xl-symbol" aria-hidden="true">' + ICON_SVG.symbol + '</div><div><h2>' + esc(title) + '</h2>' +
        (subtitle ? '<p>' + esc(subtitle) + '</p>' : '') + '</div><button type="button" class="dm-xl-x" data-x="1" title="Fermer" aria-label="Fermer">' + ICON_SVG.close + '</button></div>';
    }
    function setMsg(win, kind, text) {
      var m = win.querySelector('.dm-xl-msg');
      m.className = 'dm-xl-msg' + (text ? ' dm-xl-msg--' + kind : '');
      m.textContent = text || '';
    }

    /* Sélections dépendantes : fichier → feuilles → objets détectés (réponses tardives ignorées) */
    function sourcePicker(win, kindOf, initial, onChange) {
      var file = win.querySelector('[name=file]'), sheet = win.querySelector('[name=sheet]'), objn = win.querySelector('[name=object]');
      var lists = { file: win.querySelector('#dm-xl-files'), sheet: win.querySelector('#dm-xl-sheets'), object: win.querySelector('#dm-xl-objects') };
      var lecture = creerLecture(), st = lecture.state;
      function fill(dl, values) { dl.innerHTML = values.map(function (v) { return '<option value="' + esc(v) + '"></option>'; }).join(''); }
      function objects() {
        if (!st.inspected) return [];
        var k = kindOf();
        return st.inspected.objets.filter(function (o) { return o.utilisable && o.sheet === sheet.value.trim() && (k === 'chart' ? o.type === 'chart' : o.type !== 'chart'); });
      }
      function refreshLists() {
        fill(lists.sheet, st.inspected ? st.inspected.feuilles.map(function (f) { return f.name; }) : []);
        var noms = [];
        objects().forEach(function (o) { aliasDe(o).forEach(function (n) { if (noms.indexOf(n) === -1) noms.push(n); }); });
        fill(lists.object, noms);
      }
      function resultat(my, demande, ok) {
        return { ok: ok, chemin: demande, token: my, source: ok ? st.inspected.source : null };
      }
      function inspect(force) {
        var v = normalizePath(file.value);
        if (v !== st.key) lecture.invalider();   // dès le changement de chemin, avant toute nouvelle requête
        if (!v) {
          if (file.value.trim()) { st.error = 'Chemin du fichier Excel invalide : guillemets sans chemin (utilisez le chemin tel que copié par Windows, avec ou sans guillemets autour).'; refreshLists(); onChange(); }
          return Promise.resolve(resultat(st.token, '', false));
        }
        if (v !== file.value) file.value = v;   // le champ montre le chemin réellement utilisé (sans guillemets enveloppants)
        if (!force && v === st.key && (st.inspected || st.error) && !st.busy) return Promise.resolve(resultat(st.token, v, !!(st.inspected && !st.error)));
        var bad = pathProblem(v);
        if (bad) { lecture.invalider(); st.error = bad; refreshLists(); onChange(); return Promise.resolve(resultat(st.token, v, false)); }
        if (st.ferme) return Promise.resolve(resultat(0, v, false));
        var my = lecture.demarrer(v), demande = v;
        onChange();
        return Promise.resolve().then(function () { return ctx.adapter.inspecter({ chemin: demande }); }).then(function (res) {
          if (!lecture.appliquer(my, demande, res)) return;
          if (!res.feuilles.some(function (f) { return f.name === sheet.value.trim(); })) { sheet.value = ''; objn.value = ''; }
        }, function (err) {
          lecture.appliquer(my, demande, null, (err && err.message) || 'Classeur illisible.');
        }).then(function () {
          var ok = my === st.token && !st.ferme && !!st.inspected && !st.error && normalizePath(file.value) === demande;
          if (my === st.token && !st.ferme) { refreshLists(); onChange(); }
          return resultat(my, demande, ok);
        });
      }
      file.addEventListener('change', function () { inspect(true); });   // même chemin après Ctrl+S : relire la version enregistrée
      file.addEventListener('input', function () {
        var v = normalizePath(file.value);
        if (v !== st.key) { lecture.invalider(); refreshLists(); onChange(); }   // n'attend pas la requête suivante
        if (v && st.files.indexOf(v) !== -1) inspect();
      });
      sheet.addEventListener('input', function () { refreshLists(); onChange(); });
      objn.addEventListener('input', onChange);
      objn.addEventListener('focus', function () { if (normalizePath(file.value)) inspect(true); });
      if (ctx.adapter) {
        Promise.resolve().then(function () { return ctx.adapter.fichiers(); }).then(function (res) {
          if (destroyed) return;
          st.files = res.fichiers.map(function (f) { return f.display; });
          fill(lists.file, st.files);
          if (!res.actif) { st.error = 'Automatisation Excel inactive : aucun emplacement Excel autorisé n\'est configuré sur ce serveur.'; onChange(); }
        }, function () {});
      }
      if (initial) { file.value = initial; setTimeout(function () { if (!destroyed) inspect(); }, 0); }   // après l'initialisation de l'appelant
      return {
        state: st, objects: objects,
        selected: function () {
          return st.inspected ? choisirObjet(st.inspected.objets, sheet.value, objn.value, kindOf()) : null;
        },
        reasonFor: function () {
          return st.inspected ? motifObjet(st.inspected.objets, sheet.value, objn.value, kindOf()) : null;
        },
        reread: function () { return inspect(true); },
        contexte: function () { return { chemin: normalizePath(file.value), sheet: sheet.value.trim(), objet: objn.value.trim(), kind: kindOf() }; },
        absence: function () {
          if (st.error) return st.error;
          var motif = st.inspected ? motifObjet(st.inspected.objets, sheet.value, objn.value, kindOf()) : null;
          if (motif) return 'Objet non importable : ' + motif + '.';
          if (!st.inspected) return 'Classeur non lu : enregistrez-le dans Excel (Ctrl+S) sans le fermer, puis réessayez. Trame ne lit que la version enregistrée.';
          return 'Objet introuvable dans la dernière version enregistrée de ce classeur pour ce type : vérifiez la feuille et le nom, enregistrez (Ctrl+S), puis réessayez.';
        },
        source: function () { return st.inspected ? st.inspected.source : null; },
        refresh: refreshLists,
        abandon: function () { lecture.fermer(); refreshLists(); },
        reset: function () { lecture.invalider(); refreshLists(); }
      };
    }

    /* --- P9-12C : Créer (« Lier un objet Excel ») ---------------------------------------------------------- */
    function openCreate() {
      var kind = 'table';
      var win = modal(header('Lier un objet Excel', 'Importez un tableau ou un graphique existant dans votre présentation.') +
        '<form class="dm-xl-form" novalidate><div class="dm-xl-window__body">' +
        '<span class="dm-xl-label">1. Quel objet importer ?</span>' +
        '<div class="dm-xl-modes" role="group" aria-label="Type d\'objet">' +
        '<button type="button" class="dm-xl-mode" data-kind="table" aria-pressed="true">' + ICON_SVG.table + '<span><strong>Tableau</strong><small>Cellules Excel</small></span></button>' +
        '<button type="button" class="dm-xl-mode" data-kind="chart" aria-pressed="false">' + ICON_SVG.chart + '<span><strong>Graphique</strong><small>Graphique Excel</small></span></button></div>' +
        field('name', '2. Nom de l\'automatisation', TIPS.name, '', 'Ex. Performances mensuelles') +
        field('file', '3. Fichier Excel', TIPS.file, '<span class="dm-xl-hint">Sur le serveur</span>', '', 'dm-xl-files') +
        '<div class="dm-xl-inline">' + field('sheet', '4. Feuille', TIPS.sheet, '', '', 'dm-xl-sheets') + field('object', '5. Nom de l\'objet', TIPS.object, '', '', 'dm-xl-objects') + '</div>' +
        '<div class="dm-xl-preview-row" aria-live="polite"><div class="dm-xl-preview-row__icon" aria-hidden="true">▦</div><div class="dm-xl-preview-row__copy"><div class="dm-xl-preview-row__title"></div><div class="dm-xl-preview-row__desc"></div></div><span class="dm-xl-preview-row__tag">TABLEAU</span></div>' +
        '</div><div class="dm-xl-msg" role="status" aria-live="polite"></div><div class="dm-xl-identity" hidden></div>' +
        '<div class="dm-xl-window__foot"><span></span><div class="dm-xl-actions"><button type="reset" class="dm-xl-btn">Réinitialiser</button><button type="submit" class="dm-xl-btn dm-xl-btn--primary">Lier à Trame</button></div></div></form>', 'Lier un objet Excel');
      var form = win.querySelector('form'), busy = false;
      var picker = sourcePicker(win, function () { return kind; }, '', update);
      lectureCourante = picker;
      function update() {
        Array.prototype.forEach.call(win.querySelectorAll('.dm-xl-mode'), function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-kind') === kind)); });
        var o = form.object.value.trim(), f = normalizePath(form.file.value).split(/[\\/]/).pop(), s = form.sheet.value.trim();
        win.querySelector('.dm-xl-preview-row__icon').textContent = kind === 'table' ? '▦' : '⌁';
        win.querySelector('.dm-xl-preview-row__tag').textContent = kind === 'table' ? 'TABLEAU' : 'GRAPHIQUE';
        win.querySelector('.dm-xl-preview-row__title').textContent = o || 'Nom de l\'objet';
        win.querySelector('.dm-xl-preview-row__desc').textContent = (f || 'Fichier Excel') + ' · ' + (s || 'Feuille');
        var st = picker.state;
        if (st.error) setMsg(win, 'error', st.error);
        else if (st.busy) setMsg(win, 'info', 'Lecture du classeur…');
        else if (picker.reasonFor()) setMsg(win, 'error', 'Objet non importable : ' + picker.reasonFor() + '.');
        else setMsg(win, '', '');
      }
      win.addEventListener('click', function (e) {
        var m = e.target.closest && e.target.closest('.dm-xl-mode');
        if (m) { kind = m.getAttribute('data-kind'); if (!picker.selected()) form.object.value = ''; picker.refresh(); update(); }   // type changé : objet incompatible retiré
        if (e.target.closest && e.target.closest('[data-x]')) closeDialog();
      });
      form.addEventListener('reset', function () { setTimeout(function () { kind = 'table'; picker.reset(); update(); }, 0); });
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        if (busy) return;
        var name = form.name.value.trim();
        if (!name || !normalizePath(form.file.value) || !form.sheet.value.trim() || !form.object.value.trim()) { setMsg(win, 'error', 'Renseignez le nom de l\'automatisation, le fichier Excel, la feuille et le nom de l\'objet.'); return; }
        if (Array.from(name).length > 80) { setMsg(win, 'error', 'Le nom de l\'automatisation est trop long (80 caractères au plus).'); return; }
        busy = true; setMsg(win, 'info', 'Lecture de la dernière version enregistrée…');
        var attendu = picker.contexte();
        picker.reread().then(function (lecture) {
          if (destroyed || !dialog || dialog.win !== win) return;
          if (contextePerime(attendu, picker.contexte(), lecture, picker.state.token)) { busy = false; setMsg(win, 'error', 'La sélection a changé pendant la lecture : rien n\'a été importé.'); return; }
          var o = picker.selected(), src = lecture.source;
          if (!lecture.ok || !src || !o) { busy = false; setMsg(win, 'error', picker.absence()); return; }
          setMsg(win, 'info', 'Importation…');
          var slideId = ctx.slideId();
          return Promise.resolve().then(function () { return ctx.adapter.lire({ root: src.root, path: src.path }, [{ type: o.type, name: o.name, sheet: o.sheet, scope: o.scope }]); }).then(function (res) {
          busy = false;
          if (destroyed || !dialog || dialog.win !== win) return;
          if (contextePerime(attendu, picker.contexte(), lecture, picker.state.token)) { setMsg(win, 'error', 'La sélection a changé pendant l\'importation : rien n\'a été créé.'); return; }
          var r = res.resultats[0];
          if (!r.ok) { setMsg(win, 'error', r.erreur); return; }   // aucun objet ni liaison créés
          var dups = duplicateLabels(r.objet);
          if (dups.length) { askIdentity(r, res, dups); return; }   // P11-37 C : jamais de choix silencieux du mode
          finishCreate(r, res, 'label');
        }, function (err) {
          busy = false;
          if (dialog && dialog.win === win) setMsg(win, 'error', (err && err.message) || 'Classeur indisponible : rien n\'a été créé.');
        });
        });
      });
      /** Tableau à libellés identiques ou vides : explication simple, puis choix explicite (rien n'est créé avant le clic). */
      function askIdentity(r, res, dups) {
        var box = win.querySelector('.dm-xl-identity');
        setMsg(win, '', '');
        box.hidden = false;
        box.innerHTML = '<strong>Ce tableau contient des libellés identiques ou vides (' + esc(dups.join(', ')) + ').</strong>' +
          '<p>Trame ne peut donc pas reconnaître une ligne par son nom. Mode « par position » : la 1re ligne d' + "'" + 'Excel correspond toujours à la 1re ligne du tableau Trame, et ainsi de suite. ' +
          'Une modification de valeur s' + "'" + 'actualise normalement ; si des lignes ou colonnes sont ajoutées, supprimées ou déplacées dans Excel, Trame vous le signale et vous demande de confirmer, ' +
          'sans pouvoir savoir où. Vous pourrez changer ce mode dans « Modifier l' + "'" + 'automatisation ».</p>' +
          '<div class="dm-xl-actions"><button type="button" class="dm-xl-btn" data-identity-cancel="1">Annuler l' + "'" + 'importation</button>' +
          '<button type="button" class="dm-xl-btn dm-xl-btn--primary" data-identity-position="1">Importer par position</button></div>';
        pendingIdentity = { r: r, res: res };
        var go = box.querySelector('[data-identity-position]'); if (go) go.focus();
      }
      var pendingIdentity = null;
      form.addEventListener('input', function () {
        if (!pendingIdentity) return;
        pendingIdentity = null;
        var b = win.querySelector('.dm-xl-identity'); b.hidden = true; b.innerHTML = '';
      });
      win.addEventListener('click', function (e) {
        var box = win.querySelector('.dm-xl-identity');
        if (e.target.closest && e.target.closest('[data-identity-cancel]')) { pendingIdentity = null; box.hidden = true; box.innerHTML = ''; setMsg(win, 'info', 'Importation annulée : rien n\'a été créé.'); return; }
        if (e.target.closest && e.target.closest('[data-identity-position]') && pendingIdentity) {
          var pi = pendingIdentity; pendingIdentity = null; box.hidden = true; box.innerHTML = '';
          finishCreate(pi.r, pi.res, 'position');
        }
      });
      function finishCreate(r, res, identity) {
        var name = form.name.value.trim(), slideId = ctx.slideId();
        {
          var el = build(r.objet, { name: name, source: res.source, sha256: res.empreinte.sha256, identity: identity }, ctx.size(slideId));
          var done = ctx.commit('excel-create', function (d) {
            var s = U.findSlide(d, slideId);
            if (!s) return U.fail(C.ERROR_CODES.NOT_FOUND, 'Slide introuvable.');
            s.slide.elements.push(el);
          }, { select: { slideId: slideId, elementId: el.elementId } });
          if (!done || done.ok === false) { setMsg(win, 'error', 'Importation refusée : ' + ((done && done.message) || 'objet incohérent.') + ' Rien n\'a été créé.'); return; }
          var cur = U.findElement(project(), el.elementId);
          if (cur) setCheck(cur.element, (res.avertissements || []).concat(r.objet.warnings || []).length ? 'warning' : 'ok',
            (res.avertissements || []).concat(r.objet.warnings || []).join(' ') || 'Données importées depuis le classeur (valeurs du fichier, sans recalcul par Trame).');
          closeDialog();
          ctx.toast('« ' + name + ' » importé dans la slide ' + (U.findSlide(project(), slideId).index + 1) + '.', 'success');
          render();
        }
      }
      update();
    }
    function field(name, label, tip, extra, placeholder, listId) {
      var id = 'dm-xl-f-' + name;
      return '<div class="dm-xl-field"><div class="dm-xl-label-row"><label for="' + id + '">' + esc(label) + '</label>' + help('dm-xl-t-' + name, label.replace(/^\d\. /, ''), tip) + (extra || '') + '</div>' +
        '<input type="text" id="' + id + '" name="' + name + '" autocomplete="off" spellcheck="false"' + (placeholder ? ' placeholder="' + esc(placeholder) + '"' : '') + (listId ? ' list="' + listId + '"' : '') + '>' +
        (listId ? '<datalist id="' + listId + '"></datalist>' : '') + '</div>';
    }

    /* --- P9-12D : Modifier ------------------------------------------------------------------------------------ */
    function openEdit(x) {
      var l = x.link;
      var win = modal(header('Modifier l\'automatisation', '') +
        '<form class="dm-xl-form" novalidate><div class="dm-xl-window__body">' +
        '<div class="dm-xl-current"><div class="dm-xl-current__icon" aria-hidden="true">' + ICON_SVG[l.kind] + '</div><div class="dm-xl-current__copy"><div class="dm-xl-current__title">' + esc(x.element.name || l.name) + '</div>' +
        '<div class="dm-xl-current__sub">Diapositive ' + (x.slideIndex + 1) + ' · ' + KIND_LABEL[l.kind] + ' lié</div></div><span class="dm-xl-current__type">' + (l.kind === 'table' ? 'TABLEAU' : 'GRAPHIQUE') + '</span></div>' +
        field('name', 'Nom de l\'automatisation', TIPS.name, '', '') +
        '<span class="dm-xl-section">Source Excel</span>' + field('file', 'Fichier Excel', TIPS.file, '', '', 'dm-xl-files') +
        '<div class="dm-xl-inline">' + field('sheet', 'Feuille', TIPS.sheet, '', '', 'dm-xl-sheets') + field('object', 'Objet Excel', TIPS.object, '', '', 'dm-xl-objects') + '</div>' +
        (l.kind === 'table' ? '<span class="dm-xl-section">Identification des lignes</span><div class="dm-xl-idmode" role="radiogroup" aria-label="Identification des lignes">' +
          '<label><input type="radio" name="identity" value="label"><span><strong>Par libellé unique</strong><small>Les personnalisations suivent les lignes reconnues par leur libellé. Libellés identiques ou vides : actualisation refusée.</small></span></label>' +
          '<label><input type="radio" name="identity" value="position"><span><strong>Par position</strong><small>La n-ième ligne d' + "'" + 'Excel correspond à la n-ième ligne du tableau. Libellés identiques ou vides acceptés ; tout changement de dimensions demande une confirmation.</small></span></label></div>' : '') +
        '</div><div class="dm-xl-msg" role="status" aria-live="polite"></div>' +
        '<div class="dm-xl-window__foot"><span></span><div class="dm-xl-actions"><button type="button" class="dm-xl-btn" data-cancel="1">Annuler</button><button type="submit" class="dm-xl-btn dm-xl-btn--primary">Enregistrer</button></div></div></form>', 'Modifier l\'automatisation');
      var form = win.querySelector('form'), submit = win.querySelector('[type=submit]'), busy = false, pendingCheck = null;
      form.name.value = l.name; form.sheet.value = l.source.sheet; form.object.value = l.source.objectName;
      var initialIdentity = isPositionMode(l) ? 'position' : 'label';
      function wantedIdentity() { var c = win.querySelector('input[name=identity]:checked'); return c ? c.value : initialIdentity; }
      var initialRadio = win.querySelector('input[name=identity][value=' + initialIdentity + ']'); if (initialRadio) initialRadio.checked = true;
      var initialFile = display(l.source);
      var picker = sourcePicker(win, function () { return l.kind; }, initialFile, sync);
      lectureCourante = picker;
      function values() { return { name: form.name.value.trim(), file: normalizePath(form.file.value), sheet: form.sheet.value.trim(), object: form.object.value.trim() }; }
      function sourceChanged(v) { return v.file !== initialFile || v.sheet !== l.source.sheet || v.object !== l.source.objectName; }
      function sync() {
        var v = values();
        submit.disabled = busy || (v.name === l.name && !sourceChanged(v) && wantedIdentity() === initialIdentity);
        if (pendingCheck && JSON.stringify(pendingCheck.values) !== JSON.stringify(v)) { pendingCheck = null; submit.textContent = 'Enregistrer'; setMsg(win, '', ''); }
        if (!pendingCheck) {
          if (picker.state.error && sourceChanged(v)) setMsg(win, 'error', picker.state.error);
          else if (picker.reasonFor() && sourceChanged(v)) setMsg(win, 'error', 'Objet non importable : ' + picker.reasonFor() + '.');
          else if (!busy) setMsg(win, '', '');
        }
      }
      form.name.addEventListener('input', sync);
      win.addEventListener('change', function (e) { if (e.target && e.target.name === 'identity') sync(); });
      win.addEventListener('click', function (e) {
        if (e.target.closest && (e.target.closest('[data-x]') || e.target.closest('[data-cancel]'))) closeDialog();
      });
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        if (busy) return;
        var v = values();
        if (!v.name || !v.file || !v.sheet || !v.object) { setMsg(win, 'error', 'Renseignez le nom de l\'automatisation, le fichier Excel, la feuille et le nom de l\'objet.'); return; }
        if (Array.from(v.name).length > 80) { setMsg(win, 'error', 'Le nom de l\'automatisation est trop long (80 caractères au plus).'); return; }
        var cur = U.findElement(project(), x.element.elementId);
        if (!cur || JSON.stringify(cur.element.excelLink) !== JSON.stringify(l)) { setMsg(win, 'error', 'Automatisation modifiée ou supprimée entre-temps : fermez puis rouvrez ce menu.'); return; }
        var wanted = wantedIdentity(), idChanged = l.kind === 'table' && wanted !== initialIdentity;
        if (idChanged && sourceChanged(v)) { setMsg(win, 'error', 'Modifiez le mode d' + "'" + 'identification des lignes séparément de la source Excel : enregistrez l' + "'" + 'un, puis l' + "'" + 'autre.'); return; }
        if (idChanged) {   // P11-37 C : changement EXPLICITE de mode, une étape Annuler / Rétablir, aucune donnée ni mise en forme touchée
          var why = identityChangeProblem(cur.element, wanted);
          if (why) { setMsg(win, 'error', 'Changement refusé : ' + why); return; }
        }
        if (!sourceChanged(v)) {   // nom et / ou mode d'identification seulement
          var r1 = ctx.commit(idChanged ? 'excel-identity' : 'excel-rename', function (d) {
            var f = U.findElement(d, x.element.elementId); f.element.excelLink.name = v.name;
            if (idChanged) f.element.excelLink.identity = wanted;
          });
          if (r1 && r1.ok !== false) {
            closeDialog(); render();
            ctx.toast(idChanged ? 'Lignes identifiées ' + (wanted === 'position' ? 'par position' : 'par libellé unique') + ' (Ctrl+Z pour annuler).' : 'Automatisation renommée.', 'success');
          }
          else setMsg(win, 'error', 'Modification refusée : ' + (r1 && r1.message || 'incohérente') + '.');
          return;
        }
        // une nouvelle source est contrôlée AVANT validation ; une source invalide ne remplace jamais une liaison fonctionnelle
        if (pendingCheck) { applyEdit(pendingCheck, v); return; }
        busy = true; sync(); setMsg(win, 'info', 'Lecture de la dernière version enregistrée…');
        var attendu = picker.contexte();
        picker.reread().then(function (lecture) {
          if (destroyed || !dialog || dialog.win !== win) return;
          if (contextePerime(attendu, picker.contexte(), lecture, picker.state.token)) { busy = false; setMsg(win, 'error', 'Nouvelle source refusée, liaison actuelle conservée : la sélection a changé pendant la lecture.'); sync(); return; }
          var o = picker.selected(), src = lecture.source;
          if (!lecture.ok || !src || !o) { busy = false; setMsg(win, 'error', 'Nouvelle source refusée, liaison actuelle conservée : ' + picker.absence()); sync(); return; }
          setMsg(win, 'info', 'Contrôle de la nouvelle source…');
          return Promise.resolve().then(function () { return ctx.adapter.lire({ root: src.root, path: src.path }, [{ type: o.type, name: o.name, sheet: o.sheet, scope: o.scope }]); }).then(function (res) {
          busy = false;
          if (destroyed || !dialog || dialog.win !== win) return;
          if (contextePerime(attendu, picker.contexte(), lecture, picker.state.token)) { setMsg(win, 'error', 'Nouvelle source refusée, liaison actuelle conservée : la sélection a changé pendant la lecture.'); sync(); return; }
          var r = res.resultats[0];
          if (!r.ok) { setMsg(win, 'error', 'Nouvelle source refusée, liaison actuelle conservée : ' + r.erreur); sync(); return; }
          var now = U.findElement(project(), x.element.elementId);
          if (!now) { setMsg(win, 'error', 'Objet supprimé entre-temps.'); return; }
          var cmp = compare(now.element, now.element.excelLink, r.objet, { byHeader: true });
          if (cmp.error) { setMsg(win, 'error', 'Nouvelle source refusée, liaison actuelle conservée : ' + cmp.error); sync(); return; }
          pendingCheck = { values: values(), res: res, obj: r.objet, cmp: cmp, sig: elementSig(now.element), request: { type: o.type, name: o.name, sheet: o.sheet, scope: o.scope } };
          submit.textContent = 'Confirmer';
          setMsg(win, 'ok', 'Nouvelle source vérifiée : ' + cmp.summary + '. Vos personnalisations Trame sont conservées. Cliquez sur « Confirmer » pour appliquer.');
          sync();
        }, function (err) { busy = false; setMsg(win, 'error', 'Nouvelle source refusée, liaison actuelle conservée : ' + ((err && err.message) || 'classeur indisponible.')); sync(); });
        });
      });
      function applyEdit(pc, v) {
        if (busy) return;
        var attendu = picker.contexte();
        busy = true; sync();
        var noeuds = Array.prototype.filter.call(win.querySelectorAll('input, button[type=submit]'), function () { return true; });
        noeuds.forEach(function (n) { n.disabled = true; });
        function restaurer() {
          busy = false;
          noeuds.forEach(function (n) { n.disabled = false; });
          if (dialog && dialog.win === win) sync();
        }
        function etat(vr) {
          var ouvert = !destroyed && !!dialog && dialog.win === win;
          var cur = ouvert ? U.findElement(project(), x.element.elementId) : null;
          return suiteConfirmation({
            ouvert: ouvert, vrOk: !!(vr && vr.ok), erreur: vr && vr.message,
            attendu: attendu, courant: ouvert ? picker.contexte() : null,
            lien: !!(cur && cur.element.excelLink && JSON.stringify(cur.element.excelLink) === JSON.stringify(l)),
            signature: !!(cur && elementSig(cur.element) === pc.sig)
          });
        }
        setMsg(win, 'info', 'Relecture de la nouvelle source avant application…');
        verifyEdit(pc, v, {
          lire: function (src, req) { return ctx.adapter.lire(src, req); },
          find: function () { return U.findElement(project(), x.element.elementId); },
          alive: function () { return !destroyed && !!dialog && dialog.win === win; },
          size: function (slideId) { return ctx.size(slideId); }
        }).then(function (vr) {
          var decision = etat(vr);
          if (!decision.ecrire) {
            if (!decision.formulaire) { busy = false; return; }   // formulaire plus récent : ne pas y écrire
            restaurer();
            if (vr && vr.kind === 'closed') return;
            pendingCheck = null; submit.textContent = 'Enregistrer'; setMsg(win, 'error', decision.message); sync(); return;
          }
          decision = etat(vr);   // immédiatement avant la mutation
          if (!decision.ecrire) {
            if (!decision.formulaire) { busy = false; return; }
            restaurer();
            pendingCheck = null; submit.textContent = 'Enregistrer'; setMsg(win, 'error', decision.message); sync(); return;
          }
          var warn = placement(vr.now.slide, vr.now.element, vr.out.element);
          var r2 = ctx.commit('excel-edit-source', function (d) { var f = U.findElement(d, x.element.elementId); f.slide.elements[f.elementIndex] = vr.out.element; });
          if (!r2 || r2.ok === false) { restaurer(); setMsg(win, 'error', 'Modification refusée : ' + (r2 && r2.message || 'objet incohérent') + '. Liaison actuelle conservée.'); sync(); return; }
          var cur = U.findElement(project(), x.element.elementId);
          if (cur) setCheck(cur.element, vr.status.status, vr.status.message);   // D4 : statut réel (avertissements conservés)
          closeDialog(); render();
          ctx.toast('Source de « ' + v.name + ' » modifiée.' + (warn.length ? ' ' + warn.join(' ') : ''), warn.length ? 'warning' : 'success', { duration: warn.length ? 7000 : 3000 });
        });
      }
      sync();
    }

    /* --- P9-12D : Supprimer (A6) ------------------------------------------------------------------------------ */
    function openDelete(x) {
      var l = x.link;
      var win = modal(header('Supprimer l\'automatisation', '') +
        '<div class="dm-xl-window__body"><p class="dm-xl-text">« ' + esc(l.name) + ' » (' + KIND_LABEL[l.kind].toLowerCase() + ', slide ' + (x.slideIndex + 1) + ').</p>' +
        '<p class="dm-xl-text dm-xl-muted">Le fichier Excel n\'est jamais modifié. Annulable avec Ctrl+Z.</p></div><div class="dm-xl-msg" role="status"></div>' +
        '<div class="dm-xl-window__foot"><button type="button" class="dm-xl-btn" data-cancel="1">Annuler</button><div class="dm-xl-actions">' +
        '<button type="button" class="dm-xl-btn dm-xl-btn--danger" data-del="object">Supprimer aussi l\'objet</button>' +
        '<button type="button" class="dm-xl-btn dm-xl-btn--primary" data-del="link">Supprimer la liaison</button></div></div>', 'Supprimer l\'automatisation');
      win.addEventListener('click', function (e) {
        if (e.target.closest && (e.target.closest('[data-x]') || e.target.closest('[data-cancel]'))) { closeDialog(); return; }
        var b = e.target.closest && e.target.closest('[data-del]');
        if (!b) return;
        var cur = U.findElement(project(), x.element.elementId);
        if (!cur || !cur.element.excelLink || cur.element.excelLink.automationId !== l.automationId) { setMsg(win, 'error', 'Automatisation déjà supprimée ou modifiée.'); return; }
        var mode = b.getAttribute('data-del');
        var r = ctx.commit(mode === 'link' ? 'excel-unlink' : 'excel-delete-object', function (d) {
          var f = U.findElement(d, x.element.elementId);
          if (mode === 'link') delete f.element.excelLink;   // l'objet garde ses dernières données et redevient éditable
          else f.slide.elements.splice(f.elementIndex, 1);
        }, mode === 'object' ? { select: { elementId: null } } : undefined);
        if (!r || r.ok === false) { setMsg(win, 'error', 'Suppression refusée : ' + (r && r.message || 'incohérente') + '.'); return; }
        delete checks[l.automationId];
        if (openView === l.automationId) openView = null;
        closeDialog(); render();
        ctx.toast(mode === 'link' ? 'Liaison Excel supprimée : l\'objet garde ses dernières données (Ctrl+Z pour annuler).' : 'Objet et liaison supprimés (Ctrl+Z pour annuler).', 'success', { duration: 4000 });
      });
    }

    /* --- P9-12E : Actualiser les modifications (comparaison puis validation) ---------------------------------- */
    function openRefresh() {
      var items = list();
      if (!items.length) return;
      var win = modal(header('Actualiser les modifications', 'Comparez les données Excel aux données enregistrées avant de les appliquer.') +
        '<div class="dm-xl-window__body"><ul class="dm-xl-diff" aria-live="polite"><li class="dm-xl-muted">Lecture des classeurs…</li></ul></div>' +
        '<div class="dm-xl-msg" role="status" aria-live="polite"></div>' +
        '<div class="dm-xl-window__foot"><span></span><div class="dm-xl-actions"><button type="button" class="dm-xl-btn" data-cancel="1">Annuler</button>' +
        '<button type="button" class="dm-xl-btn dm-xl-btn--primary" data-validate="1" disabled>Valider</button></div></div>', 'Actualiser les modifications');
      win.classList.add('dm-xl-window--wide');
      var preview = null, busy = false;
      function build() {
        preview = null;
        win.querySelector('[data-validate]').disabled = true;
        readAll(list(), function (results) {
          results.forEach(function (r) {   // statuts mis à jour même si la fenêtre a été fermée entre-temps
            var cur = U.findElement(project(), r.item.element.elementId);
            if (cur && elementSig(cur.element) === elementSig(r.item.element)) { var jj = judge(r); setCheck(cur.element, jj.status, jj.message); }
          });
          render();
          if (!dialog || dialog.win !== win) return;
          preview = results.map(function (r) {
            var cur = U.findElement(project(), r.item.element.elementId);
            var j = judge(r);
            var p = { id: r.item.link.automationId, elementId: r.item.element.elementId, name: r.item.link.name, judge: j, r: r,
              sig: cur ? elementSig(cur.element) : null, notes: [] };
            p.applicable = !!(cur && r.ok && j.cmp && !j.cmp.error && j.cmp.changed);
            if (p.applicable) {
              var out = apply(cur.element, r.obj, j.cmp, { sha256: r.sha256 }, ctx.size(cur.slide.slideId));
              p.out = out.element;
              p.notes = placement(cur.slide, cur.element, out.element).concat(refreshNotes(out.notes));   // D4 : vrais avertissements
            }
            return p;
          });
          paint();
        });
      }
      function paint() {
        var ul = win.querySelector('.dm-xl-diff');
        ul.innerHTML = preview.map(function (p, i) {
          var j = p.judge, cmp = j.cmp;
          var summary = !p.r.ok || (cmp && cmp.error) ? j.message : cmp.summary;
          var details = [];
          if (cmp && !cmp.error) {
            (cmp.headers || []).concat(cmp.values || []).slice(0, 40).forEach(function (v) { details.push(esc(v.where) + ' : ' + esc(show(v.before)) + ' → ' + esc(show(v.after))); });
            if ((cmp.values || []).length + (cmp.headers || []).length > 40) details.push('…');
            [['rowsAdded', 'Lignes ajoutées'], ['rowsRemoved', 'Lignes supprimées'], ['colsAdded', 'Colonnes ajoutées'], ['colsRemoved', 'Colonnes supprimées'],
              ['seriesAdded', 'Ajouts'], ['seriesRemoved', 'Suppressions']].forEach(function (d) { if ((cmp[d[0]] || []).length) details.push(d[1] + ' : ' + cmp[d[0]].map(esc).join(', ')); });
            if (cmp.categories) details.push('Catégories ou dates : ' + cmp.categories.before + ' → ' + cmp.categories.after + ' (de ' + esc(cmp.categories.first) + ' à ' + esc(cmp.categories.last) + ')');
            (cmp.typeChanges || []).slice(0, 40).forEach(function (t) { details.push('Type : ' + esc(t.where) + ' : ' + esc(t.before) + ' → ' + esc(t.after)); });
            (cmp.notes || []).forEach(function (n) { details.push(esc(n)); });
          }
          (p.r.warnings || []).concat(p.r.obj && p.r.obj.warnings || []).forEach(function (w) { details.push(esc(w)); });
          p.notes.forEach(function (n) { details.push('<strong>' + esc(n) + '</strong>'); });
          return '<li class="dm-xl-diff__row">' +
            '<label class="dm-xl-diff__check"><input type="checkbox" data-row="' + i + '"' + (p.applicable ? (cmp.positional || cmp.needsConfirm ? '' : ' checked') : ' disabled') + '><span>' + dot(j.status) + '<strong>' + esc(p.name) + '</strong></span></label>' +
            '<span class="dm-xl-diff__sum">' + esc(summary) + '</span>' +
            (cmp && !cmp.error && cmp.needsConfirm ? '<span class="dm-xl-diff__warn" role="note">' + esc(cmp.confirmText) + '</span>' : '') +
            (details.length ? '<details><summary>Détail</summary><ul>' + details.map(function (d) { return '<li>' + d + '</li>'; }).join('') + '</ul></details>' : '') + '</li>';
        }).join('');
        updateValidate();
      }
      function chosen() { return preview ? preview.filter(function (p, i) { var c = win.querySelector('[data-row="' + i + '"]'); return c && c.checked && p.applicable; }) : []; }
      function updateValidate() { win.querySelector('[data-validate]').disabled = busy || !chosen().length; }
      win.addEventListener('change', updateValidate);
      win.addEventListener('click', function (e) {
        if (e.target.closest && (e.target.closest('[data-x]') || e.target.closest('[data-cancel]'))) { closeDialog(); return; }   // annuler : aucune donnée modifiée
        if (!(e.target.closest && e.target.closest('[data-validate]')) || busy) return;
        var picked = chosen();
        if (!picked.length) return;
        // protections D4 / D5 : objet inchangé depuis l'aperçu, source relue identique, sinon aperçu reconstruit
        var stale = picked.filter(function (p) { var cur = U.findElement(project(), p.elementId); return !cur || elementSig(cur.element) !== p.sig; });
        if (stale.length) { setMsg(win, 'error', 'Aperçu obsolète : « ' + stale[0].name + ' » a été modifié depuis la comparaison. Rien n\'a été appliqué ; comparaison relancée.'); build(); return; }
        busy = true; updateValidate(); setMsg(win, 'info', 'Vérification que les sources n\'ont pas changé…');
        readAll(picked.map(function (p) { return p.r.item; }), function (again) {
          busy = false;
          if (!dialog || dialog.win !== win) return;
          var moved = picked.filter(function (p) {
            var a = again.filter(function (x) { return x.item.link.automationId === p.id; })[0];
            return !a || !a.ok || a.sha256 !== p.r.sha256 || a.obj.signature !== p.r.obj.signature;
          });
          var stale2 = picked.filter(function (p) { var cur = U.findElement(project(), p.elementId); return !cur || elementSig(cur.element) !== p.sig; });
          if (moved.length || stale2.length) {
            setMsg(win, 'error', 'Aperçu obsolète : ' + (moved.length ? 'la source de « ' + moved[0].name + ' » a changé' : '« ' + stale2[0].name + ' » a été modifié') + ' depuis la comparaison. Rien n\'a été appliqué ; comparaison relancée.');
            build(); return;
          }
          var res = ctx.commit('excel-refresh', function (d) {   // une seule étape Annuler / Rétablir pour toute la validation
            picked.forEach(function (p) { var f = U.findElement(d, p.elementId); f.slide.elements[f.elementIndex] = clone(p.out); });
          });
          if (!res || res.ok === false) { setMsg(win, 'error', 'Actualisation refusée : ' + (res && res.message || 'objet incohérent') + '. Dernières données valides conservées.'); return; }
          picked.forEach(function (p) {   // D4 : statut issu de l'évaluation réelle (avertissements conservés), jamais forcé au vert
            var cur = U.findElement(project(), p.elementId);
            if (cur) { var ev = evaluate(cur.element, p.r.obj, p.r.warnings, ctx.size(cur.slide.slideId)); setCheck(cur.element, ev.status, ev.message); }
          });
          var notes = [];
          picked.forEach(function (p) { notes = notes.concat(p.notes); });
          closeDialog(); render();
          ctx.toast(picked.length + ' automatisation' + (picked.length > 1 ? 's actualisées' : ' actualisée') + ' (Ctrl+Z pour annuler).' + (notes.length ? ' ' + notes.join(' ') : ''),
            notes.length ? 'warning' : 'success', { duration: notes.length ? 8000 : 3500 });
        });
      });
      build();
    }

    function onKey(e) {
      var k = (e.key || '').toLowerCase();
      if ((e.ctrlKey || e.metaKey) && !e.altKey && !dialog && (k === 'z' || k === 'y') && ctx.undo) {   // Annuler / Rétablir sur la page
        var t = e.target;
        if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA')) return;
        e.preventDefault(); e.stopPropagation();
        if (k === 'y' || e.shiftKey) ctx.redo(); else ctx.undo();
        return;
      }
      if (e.key === 'Tab' && !dialog) {   // le clavier reste dans la fenêtre
        var all = Array.prototype.slice.call(box.querySelectorAll('button, input, [href]')).filter(function (x) { return !x.disabled; });
        if (!all.length) return;
        var at = all.indexOf(document.activeElement);
        if (at === -1 || (e.shiftKey && at === 0) || (!e.shiftKey && at === all.length - 1)) { e.preventDefault(); all[at === -1 || !e.shiftKey ? 0 : all.length - 1].focus(); }
        return;
      }
      if (e.key !== 'Escape') return;
      if (dialog) {
        var tip = dialog.win.querySelector('.dm-xl-tip--open');
        if (tip) { tip.classList.remove('dm-xl-tip--open'); e.stopPropagation(); return; }
        closeDialog(); e.stopPropagation(); return;
      }
      e.preventDefault(); e.stopPropagation();   // Échap ferme la fenêtre seulement : le Workspace ne doit pas, en plus, désélectionner l'objet
      close();
    }
    document.addEventListener('keydown', onKey, true);
    function close() {
      if (destroyed) return;
      destroyed = true;
      Object.keys(checks).forEach(function (id) { if (checks[id].status === 'pending') delete checks[id]; });   // contrôle abandonné : jamais « en cours » indéfiniment
      closeDialog();
      document.removeEventListener('keydown', onKey, true);
      page.remove();
      if (previousFocus && previousFocus.isConnected && previousFocus.focus) previousFocus.focus();
      if (ctx.onClose) ctx.onClose();
    }

    render();
    var firstFocus = box.querySelector('[data-act="import"]') || box.querySelector('[data-act="close"]');
    if (firstFocus) firstFocus.focus();
    checkAll();
    return { refresh: function () { if (!destroyed) render(); }, close: close, node: page, box: box };
  }

  DM.excelAutomation = { open: open, lockViolation: lockViolation, collect: collect, build: build, compare: compare, apply: apply,
    choisirObjet: choisirObjet, motifObjet: motifObjet, creerLecture: creerLecture, contextePerime: contextePerime, suiteConfirmation: suiteConfirmation,
    placement: placement, duplicateLabels: duplicateLabels, identityBoundRules: identityBoundRules, identityRulesProblem: identityRulesProblem, identityChangeProblem: identityChangeProblem, normalizePath: normalizePath, pathProblem: pathProblem, statusOf: statusOf, setCheck: setCheck, evaluate: evaluate, verifyEdit: verifyEdit, readGroup: readGroup, links: links, counters: counters, STATUS_LABEL: STATUS_LABEL,
    refreshNotes: refreshNotes };
})(window.DeckMaker = window.DeckMaker || {});
