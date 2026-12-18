/* ==========================================================================
   TRAME — P12-12 : dialogue « Graphique depuis un tableau » (POC V2 : Données · Organisation · Séries · Type · Aperçu).
   Interface seulement : toute la logique de liaison est dans table-chart-link.js (moteur pur) ; l'aperçu est rendu par le
   VRAI moteur graphique (DM.workspace.charts.render). Création et « Modifier la source » = la même boîte.
   Dépend : contrats.js, table-chart-link.js. Appelé par workspace.js (ruban Insertion, menu du tableau, Création de graphique).
   ========================================================================== */
(function (DM) {
  'use strict';
  var L = DM.tableChartLink, HEADER = L && L.HEADER_KEY;
  if (!L) throw new Error('[DeckMaker:table-chart-dialog] table-chart-link.js doit être chargé avant.');
  var TYPES = [['line', 'Courbes'], ['column', 'Colonnes'], ['bar', 'Barres'], ['area', 'Aires'], ['pie', 'Secteurs'], ['doughnut', 'Anneau'], ['scatter', 'Nuage de points'], ['combo', 'Combiné']];
  var TYPE_TIPS = { pie: 'Une seule série, valeurs positives ou nulles', doughnut: 'Une seule série, valeurs positives ou nulles', scatter: 'Abscisses numériques', combo: 'Associer colonnes, courbes et aires' };
  var X_MODES = [['category', 'Catégories'], ['number', 'Numérique (XY)'], ['date', 'Dates']];
  var HELP_SEL = 'Glissez pour sélectionner une plage. Ctrl + clic ajoute ou retire des cellules. Cliquez sur une lettre ou un numéro pour sélectionner une colonne ou une ligne.';
  var HELP_SER = 'Cochez les séries à afficher. Vous pouvez modifier leur nom dans la légende. Les cellules source ne sont jamais modifiées.';
  var HELP_LINK = 'Le graphique se met à jour avec son tableau source. Il est créé sur la slide actuelle et conserve sa liaison si vous le déplacez.';

  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = text; return n; }
  function letter(i) { var s = ''; i += 1; while (i > 0) { var m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); } return s; }
  function key(r, c) { return r + '\u0001' + c; }
  function shown(v) {
    if (v === null || v === undefined) return '';
    if (typeof v === 'number') return new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 6 }).format(v);
    return String(v);
  }
  function help(tip) { var b = el('button', 'dm-tcd-help', '?'); b.type = 'button'; b.setAttribute('aria-label', 'Aide'); b.title = tip; b.setAttribute('data-tip', tip); return b; }

  /**
   * opts : { root, table, chart?, initialCells?, slideLabel, makeBase(type) → graphique de la variante, render(container, chart),
   *          onApply({ link, type, xKind, showLegend }), onClose() }
   */
  function open(opts) {
    var table = opts.table, g = L.grid(table), edit = !!opts.chart;
    var rowKeys = g.rows.map(function (r) { return r.key; }), colKeys = g.cols;
    var cellMap = {};
    g.rows.forEach(function (r) { cellMap[r.key] = r.cells; });
    /* En-têtes par défaut : ligne déclarée (content.sort.headerRows), sinon ligne d'en-tête historique (showHeader), sinon la 1re
       ligne SI elle ne contient que du texte (une ligne de chiffres n'est jamais prise pour des noms de séries). Décochable. */
    var declared = ((table.content.sort && table.content.sort.headerRows) || []).filter(function (k) { return rowKeys.indexOf(k) !== -1; });
    function textRow(rk) {
      var vals = colKeys.map(function (c) { var x = (cellMap[rk] || {})[c]; return x ? x.value : null; }).filter(function (v) { return v !== null && v !== undefined && v !== ''; });
      return vals.length > 0 && vals.every(function (v) { return typeof v === 'string'; });
    }
    var firstHead = declared.length ? declared[0] : g.showHeader ? HEADER : (rowKeys.length && textRow(rowKeys[0]) ? rowKeys[0] : null);
    var S = { sel: {}, orient: 'columns', headers: firstHead !== null, headerKey: firstHead, axisKey: colKeys[0] || null, off: {}, names: {}, kinds: {}, keys: {},
      type: 'line', xKind: 'category', legend: true };
    function selectAll() { S.sel = {}; rowKeys.forEach(function (r) { colKeys.forEach(function (c) { S.sel[key(r, c)] = true; }); }); }
    if (edit && opts.chart.tableLink) {
      var lk = opts.chart.tableLink;
      Object.keys(lk.cells).forEach(function (r) { lk.cells[r].forEach(function (c) { S.sel[key(r, c)] = true; }); });
      S.orient = lk.orientation; S.headers = lk.headers; S.headerKey = lk.headerKey; S.axisKey = lk.axisKey;
      (lk.seriesOff || []).forEach(function (k) { S.off[k] = true; }); S.names = Object.assign({}, lk.names); S.kinds = Object.assign({}, lk.kinds); S.keys = Object.assign({}, lk.keys);
      S.type = opts.chart.content.chartType; S.xKind = opts.chart.content.xKind === 'number' && S.type !== 'scatter' ? 'category' : opts.chart.content.xKind;
      S.legend = opts.chart.style.showLegend !== false;
    } else if (opts.initialCells && opts.initialCells.length > 1) {
      opts.initialCells.forEach(function (c) { S.sel[key(c.row === null ? HEADER : c.row, c.col)] = true; });
      if (!S.headers) S.headerKey = null;
    } else selectAll();
    var initial = JSON.stringify(S);

    var overlay = el('div', 'dm-workspace-overlay dm-tcd-overlay');
    var box = el('div', 'dm-workspace-dialog dm-tcd'); box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-label', edit ? 'Modifier la source du graphique' : 'Graphique depuis un tableau');
    overlay.appendChild(box);
    var head = el('div', 'dm-tcd-head'); head.appendChild(el('h2', 'dm-tcd-title', edit ? 'Modifier la source du graphique' : 'Graphique depuis un tableau'));
    var closeBtn = el('button', 'dm-tcd-x', '×'); closeBtn.type = 'button'; closeBtn.setAttribute('aria-label', 'Fermer'); closeBtn.title = 'Fermer (Échap)'; head.appendChild(closeBtn); box.appendChild(head);
    var body = el('div', 'dm-tcd-body'); box.appendChild(body);
    var left = el('div', 'dm-tcd-col'), right = el('div', 'dm-tcd-col dm-tcd-col--right'); body.appendChild(left); body.appendChild(right);

    // --- Données (matrice) ---
    var secData = el('section'), hd = el('div', 'dm-tcd-sechead'), hl = el('div', 'dm-tcd-heading'); hl.appendChild(el('h3', null, 'Données')); hl.appendChild(help(HELP_SEL)); hd.appendChild(hl);
    var allBtn = el('button', 'dm-tcd-link', 'Tout sélectionner'); allBtn.type = 'button'; allBtn.title = 'Sélectionner toutes les cellules du tableau'; hd.appendChild(allBtn); secData.appendChild(hd);
    var src = el('div', 'dm-tcd-source'); src.appendChild(el('strong', null, table.name || 'Tableau')); src.appendChild(el('small', null, opts.slideLabel || ''));
    var rangeLabel = el('small', 'dm-tcd-range'); src.appendChild(rangeLabel); secData.appendChild(src);
    var matrix = el('div', 'dm-tcd-matrix'); secData.appendChild(matrix);
    var legend = el('div', 'dm-tcd-legend');
    [['head', 'En-têtes'], ['axis', 'Libellés'], ['val', 'Valeurs']].forEach(function (x) { var s = el('span'); s.appendChild(el('i', 'dm-tcd-sw dm-tcd-sw--' + x[0])); s.appendChild(document.createTextNode(x[1])); legend.appendChild(s); });
    secData.appendChild(legend); left.appendChild(secData);

    // --- Organisation ---
    var secOrg = el('section', 'dm-tcd-config'), ho = el('div', 'dm-tcd-sechead'); ho.appendChild(el('h3', null, 'Organisation'));
    var resetBtn = el('button', 'dm-tcd-link', 'Réinitialiser'); resetBtn.type = 'button'; resetBtn.title = 'Rétablir la sélection et les réglages initiaux'; ho.appendChild(resetBtn); secOrg.appendChild(ho);
    function line(label, ctl, forId) { var d = el('div', 'dm-tcd-line'); var l = el(forId ? 'label' : 'span', 'dm-tcd-label', label); if (forId) l.htmlFor = forId; d.appendChild(l); d.appendChild(ctl); secOrg.appendChild(d); return d; }
    var seg = el('div', 'dm-tcd-seg'); seg.setAttribute('role', 'group'); seg.setAttribute('aria-label', 'Séries');
    var bCol = el('button', null, 'En colonnes'), bRow = el('button', null, 'En lignes'); bCol.type = bRow.type = 'button'; bCol.dataset.orient = 'columns'; bRow.dataset.orient = 'rows'; seg.appendChild(bCol); seg.appendChild(bRow);
    line('Séries', seg);
    var axisSel = el('select', 'dm-tcd-select'); axisSel.id = 'dm-tcd-axis'; axisSel.title = 'Choisir les jours, dates, catégories ou valeurs de l’axe horizontal'; line('Axe horizontal', axisSel, 'dm-tcd-axis');
    var hLine = el('div', 'dm-tcd-line'), hLab = el('label', 'dm-tcd-label dm-tcd-check'), hChk = el('input'); hChk.type = 'checkbox'; hLab.appendChild(hChk); hLab.appendChild(document.createTextNode(' En-têtes')); hLab.title = 'Utiliser les en-têtes du tableau comme noms des séries dans la légende';
    var hSel = el('select', 'dm-tcd-select'); hSel.setAttribute('aria-label', 'Ligne ou colonne des en-têtes'); hLine.appendChild(hLab); hLine.appendChild(hSel); secOrg.appendChild(hLine);
    var sh = el('div', 'dm-tcd-sechead dm-tcd-sechead--series'), hs = el('div', 'dm-tcd-heading'); hs.appendChild(el('h3', null, 'Séries à tracer')); hs.appendChild(help(HELP_SER)); sh.appendChild(hs);
    var seriesCount = el('small'); sh.appendChild(seriesCount); secOrg.appendChild(sh);
    var seriesList = el('div', 'dm-tcd-series'); secOrg.appendChild(seriesList); left.appendChild(secOrg);

    // --- Type / Aperçu / Avancé ---
    var secType = el('section'); var ht = el('div', 'dm-tcd-sechead'); ht.appendChild(el('h3', null, 'Type de graphique')); secType.appendChild(ht);
    var types = el('div', 'dm-tcd-types'); secType.appendChild(types); right.appendChild(secType);
    var secPrev = el('section'), hp = el('div', 'dm-tcd-sechead'); hp.appendChild(el('h3', null, 'Aperçu'));
    var legLab = el('label', 'dm-tcd-check dm-tcd-legendcheck'), legChk = el('input'); legChk.type = 'checkbox'; legLab.appendChild(legChk); legLab.appendChild(document.createTextNode(' Légende')); hp.appendChild(legLab); secPrev.appendChild(hp);
    var preview = el('div', 'dm-tcd-preview'); preview.setAttribute('role', 'img'); secPrev.appendChild(preview);
    var summary = el('div', 'dm-tcd-summary'); summary.setAttribute('aria-live', 'polite'); secPrev.appendChild(summary); right.appendChild(secPrev);
    var adv = el('details', 'dm-tcd-advanced'), advSum = el('summary', null, 'Options avancées '), advState = el('span', 'dm-tcd-advstate'); advSum.appendChild(advState); adv.appendChild(advSum);
    var xLine = el('div', 'dm-tcd-line'), xLab = el('label', 'dm-tcd-label', 'Type d’axe '); xLab.htmlFor = 'dm-tcd-xmode'; xLab.appendChild(help('Catégories : espacement égal. Dates : espacement selon le temps. Numérique : positions proportionnelles aux valeurs X (nuage de points).'));
    var xSel = el('select', 'dm-tcd-select'); xSel.id = 'dm-tcd-xmode'; X_MODES.forEach(function (m) { var o = el('option', null, m[1]); o.value = m[0]; xSel.appendChild(o); });
    xLine.appendChild(xLab); xLine.appendChild(xSel); adv.appendChild(xLine); right.appendChild(adv);
    var notice = el('div', 'dm-tcd-notice'); notice.setAttribute('role', 'status'); notice.hidden = true; right.appendChild(notice);

    // --- Pied ---
    var foot = el('div', 'dm-tcd-foot'), live = el('div', 'dm-tcd-live'); live.title = 'Le graphique se met à jour quand le tableau source change, même après déplacement vers une autre slide.';
    live.appendChild(el('strong', null, 'Lié au tableau')); live.appendChild(help(HELP_LINK)); foot.appendChild(live); foot.appendChild(el('span', 'dm-tcd-spacer'));
    var cancel = el('button', 'dm-ui-btn', 'Annuler'); cancel.type = 'button'; var create = el('button', 'dm-ui-btn dm-ui-btn--primary'); create.type = 'button';
    foot.appendChild(cancel); foot.appendChild(create); box.appendChild(foot);

    // --- état dérivé ---
    function toLink() {
      var cells = {};
      rowKeys.forEach(function (r) { var cs = colKeys.filter(function (c) { return S.sel[key(r, c)]; }); if (cs.length) cells[r] = cs; });
      var base = opts.chart && opts.chart.tableLink;
      var l = L.defaultLink(base ? base.tableElementId : table.elementId, cells, { orientation: S.orient, headers: S.headers, headerKey: S.headerKey, axisKey: S.axisKey });
      l.seriesOff = Object.keys(S.off).filter(function (k) { return S.off[k]; }); l.names = Object.assign({}, S.names); l.kinds = Object.assign({}, S.kinds); l.keys = Object.assign({}, S.keys);
      if (base && base.orientation === S.orient) ['labels', 'autoKinds', 'autoFormat'].forEach(function (n) { if (base[n]) l[n] = Object.assign({}, base[n]); });
      l.tableElementId = table.elementId;
      return l;
    }
    function analyseNow() {
      var l = toLink();
      if (!Object.keys(l.cells).length) return { error: 'Sélectionnez des valeurs et au moins une série.', warnings: [], series: [], obs: [], dim: [], head: null, x: [], issues: [], missing: { dims: [], obs: [] } };
      var xk = S.type === 'scatter' ? 'number' : S.xKind;
      return L.analyse(l, table, S.type, xk);
    }
    function selRowsCols() {
      var rs = [], cs = [];
      rowKeys.forEach(function (r) { if (colKeys.some(function (c) { return S.sel[key(r, c)]; })) rs.push(r); });
      colKeys.forEach(function (c) { if (rowKeys.some(function (r) { return S.sel[key(r, c)]; })) cs.push(c); });
      return { rs: rs, cs: cs };
    }
    function rowLabel(r) { return r === HEADER ? 'En-têtes' : 'Ligne ' + (rowKeys.indexOf(r) + (g.showHeader ? 0 : 1)); }
    function colLabel(c) { return 'Col. ' + letter(colKeys.indexOf(c)); }
    function rangeText(rc) {
      var n = Object.keys(S.sel).length; if (!n) return 'Aucune cellule';
      var r0 = rowKeys.indexOf(rc.rs[0]), r1 = rowKeys.indexOf(rc.rs[rc.rs.length - 1]), c0 = colKeys.indexOf(rc.cs[0]), c1 = colKeys.indexOf(rc.cs[rc.cs.length - 1]);
      var rect = (r1 - r0 + 1) * (c1 - c0 + 1);
      return n === rect ? letter(c0) + (r0 + (g.showHeader ? 0 : 1)) + ':' + letter(c1) + (r1 + (g.showHeader ? 0 : 1)) : n + ' cellules · sélection multiple';
    }

    // --- rendu ---
    function drawMatrix(m, rc) {
      rangeLabel.textContent = rangeText(rc);
      var t = el('table'); t.setAttribute('aria-label', 'Sélection des cellules');
      var thead = el('thead'), hr = el('tr'), corner = el('th', null, '↘'); corner.dataset.all = '1'; corner.title = 'Tout sélectionner'; hr.appendChild(corner);
      colKeys.forEach(function (c, i) { var th = el('th', rc.cs.indexOf(c) !== -1 ? 'on' : '', letter(i)); th.dataset.col = c; hr.appendChild(th); });
      thead.appendChild(hr); t.appendChild(thead);
      var tb = el('tbody');
      rowKeys.forEach(function (r, ri) {
        var tr = el('tr'), th = el('th', rc.rs.indexOf(r) !== -1 ? 'on' : '', String(ri + (g.showHeader ? 0 : 1))); if (r === HEADER) th.textContent = 'En-t.'; th.dataset.row = r; tr.appendChild(th);
        colKeys.forEach(function (c) {
          var cell = (cellMap[r] || {})[c], on = !!S.sel[key(r, c)], cls = '';
          if (on) {
            var d = S.orient === 'columns' ? c : r, o = S.orient === 'columns' ? r : c;
            cls = 'selected ' + (o === m.head ? 'head' : d === S.axisKey ? 'axis' : S.off[d] ? 'ignored' : '');
          }
          var td = el('td', cls, shown(cell && cell.value)); td.tabIndex = 0; td.dataset.r = r; td.dataset.c = c; td.setAttribute('aria-selected', on ? 'true' : 'false'); td.title = letter(colKeys.indexOf(c)) + (ri + (g.showHeader ? 0 : 1));
          tr.appendChild(td);
        });
        tb.appendChild(tr);
      });
      t.appendChild(tb); matrix.innerHTML = ''; matrix.appendChild(t);
    }
    function refresh() {
      var rc = selRowsCols(), m = analyseNow(), byCols = S.orient === 'columns';
      if (S.type === 'combo') (m.series || []).forEach(function (s) { if (!S.kinds[s.dim]) S.kinds[s.dim] = s.kind; });   // le type affiché est le type enregistré
      // choix valides : axe et en-têtes dans la sélection
      var dimOpts = byCols ? rc.cs : rc.rs.filter(function (k) { return k !== HEADER; }), obsOpts = byCols ? rc.rs : rc.cs;
      if (S.axisKey !== null && dimOpts.indexOf(S.axisKey) === -1) S.axisKey = null;
      if (S.headers && S.headerKey !== null && obsOpts.indexOf(S.headerKey) === -1) S.headerKey = obsOpts[0] === undefined ? null : obsOpts[0];
      seg.querySelectorAll('button').forEach(function (b) { b.classList.toggle('active', b.dataset.orient === S.orient); });
      hChk.checked = S.headers; hSel.innerHTML = '';
      obsOpts.forEach(function (o) { var op = el('option', null, byCols ? rowLabel(o) : colLabel(o)); op.value = o; hSel.appendChild(op); });
      hSel.value = S.headers ? (S.headerKey === null ? (obsOpts[0] || '') : S.headerKey) : ''; hSel.disabled = !S.headers || !obsOpts.length; hSel.hidden = !S.headers;
      axisSel.innerHTML = ''; var o0 = el('option', null, 'Numéros automatiques'); o0.value = ''; axisSel.appendChild(o0);
      dimOpts.forEach(function (d) {
        var hv = S.headers && m.head !== null && m.head !== undefined ? ((cellMap[byCols ? m.head : d] || {})[byCols ? d : m.head]) : null;
        var op = el('option', null, (byCols ? colLabel(d) : rowLabel(d)) + (hv && hv.value !== null && hv.value !== undefined && String(hv.value).trim() ? ' · ' + hv.value : '')); op.value = d; axisSel.appendChild(op);
      });
      axisSel.value = S.axisKey === null ? '' : S.axisKey;
      // série par série
      seriesList.innerHTML = '';
      if (!m.series || !m.series.length) seriesList.appendChild(el('div', 'dm-tcd-hint', 'Sélectionnez des cellules de valeurs.'));
      (m.series || []).forEach(function (s) {
        var row = el('div', 'dm-tcd-seriesrow'), chk = el('input'); chk.type = 'checkbox'; chk.checked = !S.off[s.dim]; chk.dataset.series = s.dim; chk.setAttribute('aria-label', 'Inclure ' + (byCols ? colLabel(s.dim) : rowLabel(s.dim)));
        row.appendChild(chk); row.appendChild(el('span', 'dm-tcd-key', byCols ? colLabel(s.dim) : rowLabel(s.dim)));
        var nm = el('input', 'dm-tcd-name'); nm.type = 'text'; nm.value = s.name; nm.dataset.name = s.dim; nm.disabled = !chk.checked; nm.title = 'Modifier le nom dans la légende'; nm.setAttribute('aria-label', 'Nom de légende ' + s.dim); row.appendChild(nm);
        if (S.type === 'combo') {
          var ks = el('select', 'dm-tcd-kind'); ks.dataset.kind = s.dim; ks.setAttribute('aria-label', 'Type ' + s.dim);
          [['column', 'Colonnes'], ['line', 'Courbe'], ['area', 'Aire']].forEach(function (k) { var op = el('option', null, k[1]); op.value = k[0]; if (s.kind === k[0]) op.selected = true; ks.appendChild(op); });
          row.appendChild(ks);
        }
        seriesList.appendChild(row);
      });
      var onN = (m.series || []).filter(function (s) { return s.on; }).length; seriesCount.textContent = onN + ' / ' + (m.series || []).length;
      types.innerHTML = '';
      TYPES.forEach(function (t) {
        var b = el('button', 'dm-tcd-type' + (t[0] === S.type ? ' active' : ''), t[1]); b.type = 'button'; b.dataset.type = t[0]; b.setAttribute('aria-pressed', t[0] === S.type ? 'true' : 'false'); b.title = TYPE_TIPS[t[0]] || t[1];
        var famPie = function (k) { return k === 'pie' || k === 'doughnut'; };
        if (edit && famPie(t[0]) !== famPie(opts.chart.content.chartType)) { b.disabled = true; b.title = 'Pour passer d’un graphique en secteurs à un autre type (ou l’inverse), créez un nouveau graphique : ses personnalisations ne seraient pas conservées.'; }
        if (edit && t[0] === 'combo' && opts.chart.content.chartType !== 'combo') { b.disabled = true; b.title = 'Combiner des types : Création de graphique › Modifier les séries.'; }
        types.appendChild(b);
      });
      xSel.value = S.type === 'scatter' ? 'number' : S.xKind; xSel.disabled = S.type === 'scatter'; legChk.checked = S.legend;
      advState.textContent = (S.type === 'scatter' ? 'number' : S.xKind) === 'category' ? '' : (S.type === 'scatter' || S.xKind === 'number') ? 'XY' : 'Dates';
      drawMatrix(m, rc);
      // aperçu par le moteur réel
      preview.innerHTML = '';
      if (m.error) { preview.appendChild(el('div', 'dm-tcd-empty', m.error)); }
      else {
        try {
          var base = opts.makeBase(S.type), built = L.buildChart(base, toLink(), table, S.type === 'scatter' ? 'number' : S.xKind, S.legend);
          if (built.model.error) preview.appendChild(el('div', 'dm-tcd-empty', built.model.error));
          else opts.render(preview, built.chart);
        } catch (err) { preview.appendChild(el('div', 'dm-tcd-empty', 'Aperçu indisponible : ' + (err && err.message || err))); }
      }
      preview.setAttribute('aria-label', 'Aperçu du graphique');
      summary.textContent = onN + ' série' + (onN !== 1 ? 's' : '') + ' · ' + (m.obs ? m.obs.length : 0) + ' point' + ((m.obs ? m.obs.length : 0) !== 1 ? 's' : '') + ' par série';
      var warn = (m.warnings || []).join(' ');
      notice.hidden = !(m.error || warn); notice.textContent = m.error ? '' : warn; notice.classList.toggle('dm-tcd-notice--warn', !!warn);
      create.disabled = !!m.error; create.title = m.error || (edit ? 'Appliquer la nouvelle source' : 'Créer un graphique lié au tableau'); create.textContent = edit ? 'Appliquer' : 'Créer le graphique';
      state.model = m;
    }
    var state = { model: null };

    // --- interactions ---
    function block(r1, c1, r2, c2) {
      var a = Math.min(rowKeys.indexOf(r1), rowKeys.indexOf(r2)), b = Math.max(rowKeys.indexOf(r1), rowKeys.indexOf(r2)), c = Math.min(colKeys.indexOf(c1), colKeys.indexOf(c2)), d = Math.max(colKeys.indexOf(c1), colKeys.indexOf(c2)), out = {};
      for (var i = a; i <= b; i++) for (var j = c; j <= d; j++) out[key(rowKeys[i], colKeys[j])] = true;
      return out;
    }
    function toggleGroup(group) { var n = Object.assign({}, S.sel), remove = Object.keys(group).every(function (k) { return n[k]; }); Object.keys(group).forEach(function (k) { if (remove) delete n[k]; else n[k] = true; }); return n; }
    var drag = null, anchor = null;
    matrix.addEventListener('pointerdown', function (e) {
      if (e.button !== 0) return;
      var t = e.target.closest('[data-r][data-c], [data-row], [data-col], [data-all]'); if (!t) return; e.preventDefault();
      var ctrl = e.ctrlKey || e.metaKey;
      if (t.dataset.all) { selectAll(); refresh(); return; }
      if (t.dataset.row !== undefined) { var rb = block(t.dataset.row, colKeys[0], t.dataset.row, colKeys[colKeys.length - 1]); S.sel = ctrl ? toggleGroup(rb) : rb; refresh(); return; }
      if (t.dataset.col !== undefined) { var cb = block(rowKeys[0], t.dataset.col, rowKeys[rowKeys.length - 1], t.dataset.col); S.sel = ctrl ? toggleGroup(cb) : cb; refresh(); return; }
      var r = t.dataset.r, c = t.dataset.c;
      if (e.shiftKey && anchor) { S.sel = block(anchor.r, anchor.c, r, c); refresh(); return; }
      anchor = { r: r, c: c }; drag = { r: r, c: c, ctrl: ctrl, base: Object.assign({}, S.sel), remove: ctrl && !!S.sel[key(r, c)] };
      applyDrag(r, c);
    });
    function applyDrag(r, c) {
      if (!drag) return; var b = block(drag.r, drag.c, r, c), s = b;
      if (drag.ctrl) { s = Object.assign({}, drag.base); Object.keys(b).forEach(function (k) { if (drag.remove) delete s[k]; else s[k] = true; }); }
      S.sel = s; refresh();
    }
    function onMove(e) { if (!drag || !(e.buttons & 1)) return; var t = document.elementFromPoint(e.clientX, e.clientY); t = t && t.closest('[data-r][data-c]'); if (t && matrix.contains(t)) applyDrag(t.dataset.r, t.dataset.c); }
    function onUp() { drag = null; }
    document.addEventListener('pointermove', onMove); document.addEventListener('pointerup', onUp);
    matrix.addEventListener('keydown', function (e) {
      var t = e.target.closest('[data-r][data-c]'); if (!t || (e.key !== ' ' && e.key !== 'Enter')) return; e.preventDefault();
      var one = {}; one[key(t.dataset.r, t.dataset.c)] = true; S.sel = (e.ctrlKey || e.metaKey) ? toggleGroup(one) : one; refresh();
    });
    allBtn.addEventListener('click', function () { selectAll(); refresh(); });
    resetBtn.addEventListener('click', function () { S = JSON.parse(initial); refresh(); });
    seg.addEventListener('click', function (e) {
      var b = e.target.closest('[data-orient]'); if (!b || b.dataset.orient === S.orient) return;
      S.orient = b.dataset.orient; S.headerKey = null; S.axisKey = null; S.off = {}; S.names = {}; S.kinds = {}; S.keys = {};
      var rc = selRowsCols(); if (S.orient === 'columns') { S.axisKey = rc.cs[0] || null; if (S.headers) S.headerKey = rc.rs[0] || null; } else { S.axisKey = null; if (S.headers) S.headerKey = rc.cs[0] || null; }
      refresh();
    });
    axisSel.addEventListener('change', function () { S.axisKey = axisSel.value === '' ? null : axisSel.value; refresh(); });
    hChk.addEventListener('change', function () { S.headers = hChk.checked; S.names = {}; if (S.headers && S.headerKey === null) { var rc = selRowsCols(); S.headerKey = (S.orient === 'columns' ? rc.rs[0] : rc.cs[0]) || null; } refresh(); });
    hSel.addEventListener('change', function () { S.headerKey = hSel.value; S.names = {}; refresh(); });
    seriesList.addEventListener('change', function (e) {
      var d = e.target.dataset; if (d.series !== undefined) { if (e.target.checked) delete S.off[d.series]; else S.off[d.series] = true; refresh(); }
      if (d.kind !== undefined) { S.kinds[d.kind] = e.target.value; refresh(); }
    });
    seriesList.addEventListener('input', function (e) { if (e.target.dataset.name !== undefined) { S.names[e.target.dataset.name] = e.target.value; refreshPreviewOnly(); } });
    function refreshPreviewOnly() {
      var m = analyseNow(); if (m.error) return;
      try { var built = L.buildChart(opts.makeBase(S.type), toLink(), table, S.type === 'scatter' ? 'number' : S.xKind, S.legend); preview.innerHTML = ''; opts.render(preview, built.chart); } catch (err) { /* aperçu précédent conservé */ }
    }
    types.addEventListener('click', function (e) {
      var b = e.target.closest('[data-type]'); if (!b || b.disabled) return; S.type = b.dataset.type;
      if (S.type === 'scatter') S.xKind = 'number'; else if (S.xKind === 'number') S.xKind = 'category'; refresh();
    });
    xSel.addEventListener('change', function () { S.xKind = xSel.value; if (S.xKind === 'number') S.type = 'scatter'; refresh(); });
    legChk.addEventListener('change', function () { S.legend = legChk.checked; refresh(); });

    function close() {
      document.removeEventListener('pointermove', onMove); document.removeEventListener('pointerup', onUp); document.removeEventListener('keydown', onKey, true);
      overlay.remove(); if (opts.onClose) opts.onClose();
    }
    function onKey(e) { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); } }
    document.addEventListener('keydown', onKey, true);
    closeBtn.addEventListener('click', close); cancel.addEventListener('click', close);
    create.addEventListener('click', function () {
      if (state.model && state.model.error) return;
      var result = { link: toLink(), type: S.type, xKind: S.type === 'scatter' ? 'number' : S.xKind, showLegend: S.legend };
      close(); opts.onApply(result);
    });
    opts.root.appendChild(overlay);
    refresh();
    create.focus();
    return { close: close, state: function () { return JSON.parse(JSON.stringify(S)); } };
  }

  DM.workspace = DM.workspace || {};
  DM.workspace.tableChartDialog = { open: open, TYPES: TYPES };
})(window.DeckMaker = window.DeckMaker || {});
