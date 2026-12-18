/* External clipboard -> native table data. Detached templates are never inserted
   in the document; only bounded values and whitelisted model styles leave here. */
(function (DM) {
  'use strict';
  var MAX_TEXT = 1024 * 1024;
  function fail(message) { return { ok: false, message: message }; }
  function limits(rows, cols) {
    var T = DM.workspace.tableStructure;
    return rows > 0 && cols > 0 && rows <= T.MAX_ROWS && cols <= T.MAX_COLS;
  }
  function tooLarge() { return fail('Collage refusé : 50 lignes et 20 colonnes au maximum, sans troncature.'); }
  function format(kind, decimals, currency) { return { kind: kind, decimals: Math.min(6, decimals || 0), currency: currency || null }; }
  function date(text) {
    var m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(text), d = m && new Date(Date.UTC(+m[3], +m[2] - 1, +m[1]));
    return d && +m[3] >= 100 && d.getUTCFullYear() === +m[3] && d.getUTCMonth() === +m[2] - 1 && d.getUTCDate() === +m[1] ? d.toISOString().slice(0, 10) : null;
  }
  function value(text, raw, forceText, numberFormat) {
    var t = text.trim(), out = { value: text, style: {} }, code = numberFormat || '';
    if (!t || forceText || /@/.test(code)) return out;
    var iso = date(t);
    if (iso) return { value: iso, style: { format: format('date') } };
    var percent = /%\s*$/.test(t) || /%/.test(code), currency = /(?:€|EUR)\s*$|^(?:€|EUR\s)/.test(t) ? 'EUR' : /(?:\$|USD)\s*$|^(?:\$|USD\s)/.test(t) ? 'USD' : /(?:£|GBP)\s*$|^(?:£|GBP\s)/.test(t) ? 'GBP' : null;
    var body = t.replace(/^(?:€|\$|£|EUR\s|USD\s|GBP\s)\s*/, '').replace(/[\s\u00a0\u202f]*(%|€|EUR|\$|USD|£|GBP)$/, '').replace(/\u2212/g, '-').trim();
    var compact = body.replace(/[ \u00a0\u202f]/g, ''), n = null;
    var decimals = (body.match(/[.,](\d+)$/) || [0, ''])[1].length;
    if (raw !== null && /^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/i.test(raw)) n = Number(raw) * (percent ? 100 : 1); // Excel ratios -> Trame percentage points
    else if (!/^[-+]?0\d/.test(compact) && !/^[-+]?[1-9]\d{0,2}[.,]\d{3}$/.test(compact) &&
        (!/[ \u00a0\u202f]/.test(body) || /^[-+]?\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:,\d+)?$/.test(body)) &&
        /^[-+]?\d+(?:[.,]\d+)?$/.test(compact)) {
      n = Number(compact.replace(',', '.'));
    }
    if (n === null || !isFinite(n) || Math.abs(n) > Number.MAX_SAFE_INTEGER || /^[-+]?\d{16,}$/.test(compact)) return out;
    out.value = n;
    out.style.format = format(percent ? 'percent' : currency ? 'currency' : 'number', decimals, currency);
    return out;
  }
  function color(input) {
    var v = (input || '').trim(), named = { black: '#000000', white: '#FFFFFF', red: '#FF0000', blue: '#0000FF', green: '#008000', yellow: '#FFFF00' };
    if (named[v.toLowerCase()]) return named[v.toLowerCase()];
    if (/^#[\da-f]{6}$/i.test(v)) return v.toUpperCase();
    if (/^#[\da-f]{3}$/i.test(v)) return '#' + v.slice(1).split('').map(function (c) { return c + c; }).join('').toUpperCase();
    var m = /^rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$/.exec(v);
    return m && m.slice(1).every(function (n) { return +n <= 255; }) ? '#' + m.slice(1).map(function (n) { return (+n).toString(16).padStart(2, '0'); }).join('').toUpperCase() : null;
  }
  function declarations(text) {
    var node = document.createElement('span'); node.style.cssText = text;
    var s = node.style, out = {}, c = color(s.color), bg = color(s.backgroundColor);
    if (s.fontWeight) out.bold = s.fontWeight === 'bold' || +s.fontWeight >= 600;
    if (s.fontStyle) out.italic = s.fontStyle === 'italic';
    if (c) out.color = c;
    if (bg) out.background = bg;
    if (/^(left|center|right)$/.test(s.textAlign)) out.align = s.textAlign;
    if (/^(top|middle|bottom)$/.test(s.verticalAlign)) out.verticalAlign = s.verticalAlign;
    var size = /^(\d+(?:\.\d+)?)pt$/.exec(s.fontSize);
    if (size && +size[1] >= 1 && +size[1] <= 4000) out.fontSizePt = +size[1];
    var m = /mso-number-format\s*:\s*("(?:\\.|[^"])*"|'(?:\\.|[^'])*'|[^;]+)/i.exec(text);
    if (m) out.numberFormat = m[1].replace(/^["']|["']$/g, '').replace(/\\/g, '');
    return out;
  }
  function htmlTable(html) {
    var template = document.createElement('template');
    template.innerHTML = html; // inert, detached; never adopted into the workspace
    var root = template.content, tables = root.querySelectorAll('table');
    if (!tables.length) return { ok: true, table: null };
    if (tables.length !== 1) return fail('Collage refusé : sélectionnez un seul tableau, sans tableau imbriqué.');
    var table = tables[0], trs = Array.prototype.slice.call(table.querySelectorAll('tr'));
    if (!limits(trs.length, 1)) return tooLarge();
    var classes = {};
    root.querySelectorAll('style').forEach(function (node) {
      var re = /([^{}]+)\{([^{}]*)\}/g, match;
      while ((match = re.exec(node.textContent))) {
        var selectors = match[1].trim().split(',').map(function (x) { return x.trim(); });
        if (selectors.every(function (x) { return /^\.[a-z0-9_-]+$/i.test(x); })) selectors.forEach(function (x) { classes[x.slice(1)] = declarations(match[2]); });
      }
    });
    root.querySelectorAll('script,style,iframe,object,embed,img,link,svg,math').forEach(function (n) { n.remove(); });
    var rows = trs.map(function () { return []; }), occupied = {}, merges = [], formulas = 0, cols = 0;
    for (var r = 0; r < trs.length; r++) {
      var cells = Array.prototype.filter.call(trs[r].children, function (n) { return /^(TD|TH)$/.test(n.tagName); }), c = 0;
      for (var j = 0; j < cells.length; j++) {
        while (occupied[r + '|' + c]) c++;
        var td = cells[j], rs = Number(td.getAttribute('rowspan') || 1), cs = Number(td.getAttribute('colspan') || 1);
        if (!Number.isInteger(rs) || !Number.isInteger(cs) || rs < 1 || cs < 1 || r + rs > trs.length) return fail('Collage refusé : fusion HTML non représentable.');
        if (!limits(r + rs, c + cs)) return tooLarge();
        for (var rr = r; rr < r + rs; rr++) for (var cc = c; cc < c + cs; cc++) {
          if (occupied[rr + '|' + cc]) return fail('Collage refusé : les fusions HTML se chevauchent.');
          occupied[rr + '|' + cc] = true;
        }
        var style = {};
        td.classList.forEach(function (cl) { Object.assign(style, classes[cl] || {}); });
        Object.assign(style, declarations(td.getAttribute('style') || ''));
        td.querySelectorAll('br').forEach(function (n) { n.replaceWith(document.createTextNode('\n')); });
        var raw = td.getAttribute('x:num'), forceText = td.hasAttribute('x:str'), parsed = value(td.textContent || '', raw, forceText, style.numberFormat);
        delete style.numberFormat;
        Object.assign(parsed.style, style);
        if (td.hasAttribute('x:fmla') || /^\s*=/.test(parsed.value)) formulas++;
        rows[r][c] = parsed;
        if (rs > 1 || cs > 1) merges.push({ r: r, c: c, rowSpan: rs, colSpan: cs });
        c += cs; cols = Math.max(cols, c);
      }
    }
    if (!cols) return fail('Collage refusé : tableau HTML vide de cellules.');
    for (var ri = 0; ri < rows.length; ri++) for (var ci = 0; ci < cols; ci++) if (!rows[ri][ci]) rows[ri][ci] = { value: '', style: {} };
    return { ok: true, table: { rows: rows, merges: merges, formulas: formulas, source: 'html' } };
  }
  function tsv(text) {
    if (!/\t/.test(text)) return { ok: true, table: null };
    text = text.replace(/\r\n?/g, '\n');
    var rows = [], row = [], field = '', quoted = false, start = true;
    for (var i = 0; i < text.length; i++) {
      var ch = text[i];
      if (ch === '"' && (quoted || start)) {
        if (quoted && text[i + 1] === '"') { field += '"'; i++; } else quoted = !quoted;
      } else if (!quoted && (ch === '\t' || ch === '\n')) {
        row.push(value(field, null, false)); field = ''; start = true;
        if (row.length > DM.workspace.tableStructure.MAX_COLS) return tooLarge();
        if (ch === '\n') { rows.push(row); row = []; if (rows.length > DM.workspace.tableStructure.MAX_ROWS) return tooLarge(); }
        continue;
      } else field += ch;
      start = false;
    }
    if (quoted) return fail('Collage refusé : guillemets TSV non fermés.');
    if (field || row.length || !text.endsWith('\n')) { row.push(value(field, null, false)); rows.push(row); }
    var cols = rows.reduce(function (n, r) { return Math.max(n, r.length); }, 0);
    if (!limits(rows.length, cols)) return tooLarge();
    rows.forEach(function (r) { while (r.length < cols) r.push({ value: '', style: {} }); });
    return { ok: true, table: { rows: rows, merges: [], formulas: rows.flat().filter(function (c) { return /^\s*=/.test(c.value); }).length, source: 'tsv' } };
  }
  function parse(data) {
    if ((data.html || '').length > MAX_TEXT || (data.text || '').length > MAX_TEXT) return fail('Collage refusé : presse-papiers trop volumineux (1 Mio maximum par format).');
    if (data.html) { var result = htmlTable(data.html); if (!result.ok || result.table) return result; }
    return tsv(data.text || '');
  }
  /* P7 — collage spécial (menu Coller). UN SEUL chemin de collage de cellules : chaque mode choisit seulement ce qui
     part de la source (contenu, style, fusions, transposition). Bug features n° 11 de la Phase 8 : ces six modes sont
     réalisés ici ; ne pas les redévelopper. 'all' = collage normal (P5-13), inchangé ; 'source' en est le nom explicite. */
  var MODES = Object.freeze({
    all: { content: 'cell', style: 'source', merges: true, keepFormula: true },   // P11-28 : Ctrl+V, « source » et « dest » collent la formule telle qu'écrite (aucune translation)
    source: { content: 'cell', style: 'source', merges: true, keepFormula: true },
    values: { content: 'value', style: 'dest', merges: false },
    formulas: { content: 'cell', style: 'dest', merges: false },
    formats: { content: 'none', style: 'source', merges: true },
    dest: { content: 'cell', style: 'number', merges: true, keepFormula: true },
    transpose: { content: 'cell', style: 'source', merges: true, transpose: true }
  });
  var TURN = { top: 'left', left: 'top', bottom: 'right', right: 'bottom' };
  /** Transposition d'une formule : décalage relatif pivoté (lignes ↔ colonnes), référence absolue inchangée ;
      référence mixte ($A1, A$1) : null (ambiguë, refusée). from / to : position de la cellule avant / après. */
  function transposeFormula(expr, from, to) {
    var mixed = false;
    var out = DM.calculationModel.rewrite(expr, function (ref) {
      if (!!ref.absoluteRow !== !!ref.absoluteColumn) { mixed = true; return ref; }
      if (ref.absoluteRow) return { row: ref.row, col: ref.col };
      return { row: to.row + ref.col - from.col, col: to.col + ref.row - from.row };
    });
    return mixed ? null : out;
  }
  function blank(cell) { return !cell || !cell.formula && (cell.value === '' || cell.value === null || cell.value === undefined); }
  /** P11-13 : même calcul que le rendu, y compris la compaction DÉJÀ présente dans un tableau importé.
      Ni compression supplémentaire ni changement des hauteurs affichées ne sont permis par un collage. */
  function checkGeometry(before, after, geometry) {
    var T = DM.workspace.tables, H = (geometry || {}).slideHeightPt || 540;
    if (JSON.stringify(before.layout) !== JSON.stringify(after.layout) ||
        JSON.stringify(before.content.columns) !== JSON.stringify(after.content.columns) ||
        JSON.stringify(before.content.rows.map(function (r) { return r.rowKey; })) !== JSON.stringify(after.content.rows.map(function (r) { return r.rowKey; })) ||
        JSON.stringify(before.style.columnStyles) !== JSON.stringify(after.style.columnStyles) ||
        JSON.stringify(before.style.rowStyles) !== JSON.stringify(after.style.rowStyles)) {
      return fail('Collage refusé : il modifierait les dimensions du tableau, ses colonnes ou ses lignes.');
    }
    function measure(e) {
      var fit = T.rowLayout(e, Math.max(0, e.layout.height * H - T.frameBorderInsetPt(e)));
      var nat = T.naturalHeights(e, fit.pad, fit.hx, fit.k), rs = e.style.rowStyles || {};
      return { fit: fit, rows: e.content.rows.map(function (r) {
        var fixed = (rs[r.rowKey] || {}).heightPt;
        return typeof fixed === 'number' ? Math.max(fixed, nat.rows[r.rowKey]) : fit.heights[r.rowKey];
      }) };
    }
    var old = measure(before), next = measure(after), eps = 1e-6;
    /* P12-22 : message précis — la ligne nommée est celle dont le contenu collé demande plus de hauteur (police, renvoi à la
       ligne, bordure), et non la première ligne dont la hauteur partagée varierait. */
    function culprit() {
      var a = T.naturalHeights(before, old.fit.pad, old.fit.hx, old.fit.k).rows, b = T.naturalHeights(after, old.fit.pad, old.fit.hx, old.fit.k).rows, out = [];
      after.content.rows.forEach(function (r, i) { if (b[r.rowKey] > a[r.rowKey] + eps) out.push(i + 1); });
      return out.length ? (out.length > 1 ? 'les lignes ' + out.join(', ') : 'la ligne ' + out[0]) + ' demanderai' + (out.length > 1 ? 'ent' : 't') + ' plus de hauteur' : null;
    }
    if (next.fit.overflow || next.fit.narrow) return fail('Collage refusé : le contenu déborde de la hauteur ou de la largeur disponible dans les cellules de destination.');
    if (next.fit.k < old.fit.k - eps || next.fit.hx < old.fit.hx - eps || next.fit.pad < old.fit.pad - eps) {
      var c1 = culprit();
      return fail('Collage refusé : ' + (c1 ? c1 + ' : il faudrait' : 'le contenu ou la mise en forme demanderait de') + ' comprimer davantage les cellules. Dimensions conservées.');
    }
    for (var i = 0; i < old.rows.length; i++) if (Math.abs(next.rows[i] - old.rows[i]) > eps) {
      var c2 = culprit();
      return fail('Collage refusé : ' + (c2 ? c2 + ' (police ou texte plus grands que la place disponible)' : 'il modifierait la hauteur de la ligne ' + (i + 1)) + '. Dimensions conservées.');
    }
    return { ok: true };
  }
  /** Atomic copy into an existing table, sans agrandissement implicite. mode : clé de MODES ('all' par défaut). */
  function pasteRange(target, source, start, geometry, formulaOrigin, mode) {
    var U = DM.utils, T = DM.workspace.tableStructure, O = DM.workspace.ops07, M = MODES[mode || 'all'];
    if (!M) return fail('Collage refusé : mode de collage inconnu.');
    if (target.locked) return fail('Collage refusé : le tableau de destination est verrouillé.');
    var probe = U.createBlankProject(); probe.slides[0].elements = [source];
    if(DM.calculationModel && DM.calculationModel.enabled())probe.calculationContract=DM.calculationContract.version;
    if((source.bindings||[]).some(function(b){return b.role==='series'&&b.performance;})){
      probe.formulaSourceContract='trame-source-1';
      var reporting=(source.bindings||[]).find(function(b){return DM.tableData.dependsOnReporting(b);});
      if(reporting)probe.reportingDate=reporting.performance.end.requested;
    }
    var valid = U.validateProject(probe);
    if (!valid.ok || source.kind !== 'table') return fail('Collage refusé : plage source invalide.');
    var nr = source.content.rows.length, nc = source.content.columns.length;
    var tr = M.transpose ? nc : nr, tc = M.transpose ? nr : nc;   // taille collée
    if (!T.dimensions(nr, nc) || !start || start.r < 0 || start.c < 0 || !Number.isInteger(start.r) || !Number.isInteger(start.c)) return fail('Collage refusé : destination non ambiguë requise.');
    if (!T.dimensions(start.r + tr, start.c + tc)) return tooLarge();
    if (start.r + tr > target.content.rows.length || start.c + tc > target.content.columns.length) return fail('Collage refusé : la plage dépasse la destination. Ajoutez explicitement les lignes ou colonnes nécessaires avant de coller.');
    var next = U.clone(target);
    var rows = next.content.rows, cols = next.content.columns;
    var copied = U.duplicateElement(source).element;
    function at(r, c) { return M.transpose ? { r: c, c: r } : { r: r, c: c }; }
    var mappedMerges = (copied.content.merges || []).map(function (m) {
      var p = at(copied.content.rows.findIndex(function (r) { return r.rowKey === m.rowKey; }), copied.content.columns.findIndex(function (c) { return c.columnKey === m.columnKey; }));
      return { rowKey: rows[start.r + p.r].rowKey, columnKey: cols[start.c + p.c].columnKey,
        rowSpan: M.transpose ? m.colSpan : m.rowSpan, colSpan: M.transpose ? m.rowSpan : m.colSpan };
    });
    var keepMerges = next.content.merges || [];
    for (var merge of keepMerges) {
      var mr = rows.findIndex(function (r) { return r.rowKey === merge.rowKey; }), mc = cols.findIndex(function (c) { return c.columnKey === merge.columnKey; });
      if (mr >= start.r + tr || mr + merge.rowSpan <= start.r || mc >= start.c + tc || mc + merge.colSpan <= start.c) continue;
      var same = mappedMerges.some(function (m) { return m.rowKey === merge.rowKey && m.columnKey === merge.columnKey && m.rowSpan === merge.rowSpan && m.colSpan === merge.colSpan; });
      if (!same) return fail('Collage refusé : la destination contient une fusion incompatible. Aucune cellule modifiée.');
    }
    var financial = {}, dropped = {};
    next.bindings.forEach(function (b) { if (b.seriesId) financial[b.bindingId] = true; });
    next.style.cellStyles = next.style.cellStyles || {};
    var origin = formulaOrigin || { row: 0, col: 0 }, header = target.style.showHeader !== false ? 1 : 0;
    for (var r = 0; r < nr; r++) for (var c = 0; c < nc; c++) {
      var p = at(r, c), sr = copied.content.rows[r], sc = copied.content.columns[c], dr = rows[start.r + p.r], dc = cols[start.c + p.c];
      var previous = dr.cells[dc.columnKey], incoming = sr.cells[sc.columnKey];
      if (M.content !== 'none' && financial[previous.bindingId]) return fail('Collage refusé : une cellule cible est liée aux données. Modifiez sa liaison dans la sidebar Données.');
      if (M.content === 'value') {   // résultat affiché, jamais la formule ni la liaison ; la cellule de destination garde la sienne
        if (incoming.formula && incoming.formula.state === 'error') return fail('Collage des valeurs refusé : une cellule source affiche une erreur (' + (incoming.formula.error || '#VALEUR!') + '). Aucune cellule modifiée.');
        var kept = U.clone(previous);
        kept.value = incoming.value === undefined ? '' : U.clone(incoming.value);
        delete kept.formula;
        dr.cells[dc.columnKey] = kept;
      } else if (M.content === 'cell') {
        if (previous.bindingId) dropped[previous.bindingId] = true;
        var cell = dr.cells[dc.columnKey] = U.clone(incoming);
        if (cell.formula && DM.calculationModel && DM.calculationModel.enabled()) {
          var from = { row: origin.row + r, col: origin.col + c }, to = { row: start.r + header + p.r, col: start.c + p.c };
          if (!M.keepFormula) cell.formula.expr = M.transpose ? transposeFormula(cell.formula.expr, from, to) : DM.calculationModel.shift(cell.formula.expr, to.row - from.row, to.col - from.col);
          if (cell.formula.expr === null) return fail('Collage transposé refusé : une formule contient une référence mixte ($A1 ou A$1), dont la transposition serait ambiguë. Aucune cellule modifiée.');
          // Même expression que la destination : garder sa valeur, sinon calculationModel.normalize y verrait une saisie et figerait la formule.
          if (previous.formula && previous.formula.expr === cell.formula.expr) cell.value = previous.value;
        }
      }
      if (M.style === 'dest' && M.content !== 'none') {   // P11-17 : texte collé (valeurs / formules) dans une cellule au format numérique → format Texte de cette cellule seule
        var wrote = dr.cells[dc.columnKey];
        if (wrote && !wrote.formula && typeof wrote.value === 'string' && wrote.value.trim() &&
            ['number', 'percent', 'bps', 'currency'].indexOf(O.cellFormat(next, dr.rowKey, dc.columnKey).kind) >= 0) {
          var plain = U.clone((next.style.cellStyles[dr.rowKey] || {})[dc.columnKey] || {});
          plain.format = { kind: 'text', decimals: 0, currency: null };
          next.style.cellStyles[dr.rowKey] = next.style.cellStyles[dr.rowKey] || {};
          next.style.cellStyles[dr.rowKey][dc.columnKey] = plain;
        }
      }
      if (M.style === 'dest') continue;
      if (M.style === 'number') {   // mise en forme de destination ; le format numérique suit la valeur (%, devise, date)
        var mine = U.clone((next.style.cellStyles[dr.rowKey] || {})[dc.columnKey] || {});
        mine.format = U.clone(O.cellFormat(source, sr.rowKey, sc.columnKey));
        next.style.cellStyles[dr.rowKey] = next.style.cellStyles[dr.rowKey] || {};
        next.style.cellStyles[dr.rowKey][dc.columnKey] = mine;
        continue;
      }
      var style = U.clone(((source.style.cellStyles || {})[sr.rowKey] || {})[sc.columnKey] || {}), ref = { row: sr.rowKey, col: sc.columnKey };
      ['bold', 'italic', 'underline', 'fontSizePt', 'fontFamily', 'align', 'color', 'background'].forEach(function (key) {
        var v = O.effectiveCellStyle(source, ref, key);
        if (v !== undefined && v !== null) style[key] = U.clone(v);
      });
      style.format = U.clone(O.cellFormat(source, sr.rowKey, sc.columnKey));
      /* P12-22 (bug critique n° 2) : seules les bordures PROPRES de la cellule source (posées au ruban, borders) sont collées,
         pivotées pour une transposition ; le quadrillage reste celui du tableau de destination (réglage du tableau, comme
         un style de tableau PowerPoint). Avant : le quadrillage du tableau source, recalculé sur l'EXTRAIT copié, était écrit
         en bordures explicites sur chaque côté — traits inventés aux bords de la plage (devenus « extérieurs ») et, entre deux
         tableaux aux quadrillages différents, géométrie modifiée par les traits : collage refusé par les gardes P11-13 alors
         que le même collage dans le tableau source réussissait. */
      if (style.borders && M.transpose) {
        var turned = {};
        Object.keys(style.borders).forEach(function (side) { turned[TURN[side]] = style.borders[side]; });
        style.borders = turned;
      }
      next.style.cellStyles[dr.rowKey] = next.style.cellStyles[dr.rowKey] || {};
      next.style.cellStyles[dr.rowKey][dc.columnKey] = style;
    }
    if (!target.style.cellStyles && !Object.keys(next.style.cellStyles).length) delete next.style.cellStyles;
    var added = M.merges ? mappedMerges.filter(function (m) { return !keepMerges.some(function (k) { return k.rowKey === m.rowKey && k.columnKey === m.columnKey; }); }) : [];
    if (M.content === 'none') for (var am of added) {   // formats seuls : une fusion copiée ne couvre que des cellules vides et libres
      var ar = rows.findIndex(function (x) { return x.rowKey === am.rowKey; }), ac = cols.findIndex(function (x) { return x.columnKey === am.columnKey; });
      for (var rr = ar; rr < ar + am.rowSpan; rr++) for (var cc = ac; cc < ac + am.colSpan; cc++) {
        if (rr === ar && cc === ac) continue;
        var hidden = rows[rr].cells[cols[cc].columnKey];
        if (!blank(hidden) || financial[hidden.bindingId]) return fail('Collage des formats refusé : une fusion copiée couvrirait une cellule non vide ou liée de la destination. Aucune cellule modifiée.');
        // Jamais de liaison supprimée pour poser une fusion : refus atomique (décision conservatrice, à valider).
        if (hidden.bindingId) return fail('Collage des formats refusé : une fusion copiée supprimerait la liaison d\'une cellule de la destination. Aucune cellule modifiée, aucune liaison supprimée.');
      }
    }
    var used = {};
    rows.forEach(function (row) { Object.keys(row.cells).forEach(function (c) { used[row.cells[c].bindingId || row.cells[c].formula && row.cells[c].formula.sourceBindingId] = true; }); });
    next.bindings = next.bindings.filter(function (b) { return !dropped[b.bindingId] || used[b.bindingId]; }).concat(copied.bindings.filter(function (b) { return used[b.bindingId]; }));
    if (added.length) next.content.merges = keepMerges.concat(added);
    var size = checkGeometry(target, next, geometry);
    // P12-22 : remède existant indiqué quand c'est la mise en forme SOURCE (police, bordures propres) qui ne tient pas
    if (!size.ok) return M.style === 'source' ? fail(size.message + ' Pour garder la mise en forme du tableau cible : Collage spécial (Ctrl+Alt+V) › Valeurs uniquement ou Utiliser la mise en forme destination.') : size;
    var guard = O.linkedDataPreserved(target, next);
    if (!guard.ok) return guard;
    return { ok: true, element: next };
  }
  DM.workspace.tableClipboard = Object.freeze({ parse: parse, pasteRange: pasteRange, checkGeometry: checkGeometry, MODES: MODES, MAX_TEXT: MAX_TEXT });
})(window.DeckMaker = window.DeckMaker || {});
