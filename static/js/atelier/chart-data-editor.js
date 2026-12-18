/* =============================================================================
   DECK MAKER — DONNÉES DES CAMEMBERTS, ANNEAUX ET NUAGES XY (TASK 07, Agent 2)
   -----------------------------------------------------------------------------
   Fichier  : static/js/atelier/chart-data-editor.js
   Rôle     : boîte de saisie des parts (nom, valeur) et des points X / Y, ouverte par le Workspace
              (« Modifier les données », F2) à la place de la feuille à séries, qui ne convient pas à ces types.
   Publie   : DeckMaker.workspace.chartData.open({ element, container, replace(next) → Result, onClose })
   Contrat  : POC2_CONTRAT_COMMUN.md v1.2, § 7.2 (parts), § 7.3 (nuage), § 8 (liaisons).

   Règles :
   - tout se fait sur un brouillon ; « Appliquer » remplace l'élément en une seule modification
     (un seul pas d'annulation) ; « Annuler » ou Échap ferme sans rien changer ;
   - une part ou une série RELIÉE au DataLoader garde ses valeurs (lecture seule, non supprimable) ;
     la garde du Workspace (element-ops.js) le vérifie aussi ;
   - une part ajoutée reçoit une liaison vide (reliable plus tard dans le panneau Données) et une couleur ;
     une part supprimée emporte sa liaison vide et sa couleur ;
   - T05.27 : nuage — une série ajoutée ou supprimée passe par ops07.addSeries / removeSeries (série, liaisons Y et X,
     style) ; une série reliée n'est jamais supprimée (refus expliqué). opts.addSeries ouvre la boîte sur une nouvelle série.
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts;
  var U = DM.utils;
  var MAX_PARTS = C.POC2.LIMITS.slices;
  var LABEL_MAX = C.POC2.LIMITS.labelMaxLength;
  // cadenas des séries reliées : même dessin que le studio de l'accueil (studio.js), sans emoji
  var LOCK_SVG = '<svg class="dm-cde-lock__icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><rect x="3.5" y="7" width="9" height="6.5" rx="1.2"/><path d="M5.5 7V5a2.5 2.5 0 015 0v2"/></svg>';

  function el(tag, className, text) {
    var n = document.createElement(tag);
    if (className) n.className = className;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function button(label, cls) {
    var b = el('button', 'dm-ui-btn dm-ui-btn--sm' + (cls ? ' ' + cls : ''), label);
    b.type = 'button';
    return b;
  }
  function input(type, value, label) {
    var i = el('input', 'dm-ui-input');
    i.type = type === 'number' ? 'text' : type;   // saisie libre : « 1 234,5 » accepté
    if (type === 'number') i.inputMode = 'decimal';
    i.value = value === null || value === undefined ? '' : String(value).replace('.', type === 'number' ? ',' : '.');
    i.setAttribute('aria-label', label);
    return i;
  }
  /** « 1 234,5 », « -2,3 » → nombre ; '' → null ; sinon NaN. */
  function parseNumber(text) {
    if (text === null || text === undefined) return null;
    var t = String(text).replace(/[\s  ]/g, '').replace(/−/g, '-').replace(',', '.');
    if (t === '') return null;
    return /^[-+]?\d+(\.\d+)?$/.test(t) ? Number(t) : NaN;
  }
  function validDate(t) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(t)) return false;
    var d = new Date(t + 'T00:00:00Z');
    return !isNaN(d.getTime()) && d.toISOString().slice(0, 10) === t;
  }
  function linkedIds(element) {
    var out = {};
    (element.bindings || []).forEach(function (b) { if (b.seriesId) out[b.bindingId] = b; });
    (element.content.series || []).forEach(function (s) { if (s.synthetic) out[s.bindingId] = s.synthetic; });
    return out;
  }

  /* P10.5-02 (§ 7) : validation et construction EXTRAITES des boîtes (aucune règle changée) — partagées par la
     boîte de l'interface et par l'API IA (agentOperations.writeChartData) : même résultat, mêmes refus. */
  /** rows : [{ sliceKey, label, value, bindingId, linked, isNew, typed }] → { ok, value: élément } ou { ok: false, message }. */
  function buildPie(element, rows) {
    if (!rows.length) return { ok: false, message: 'Un camembert garde au moins une part.' };
    var next = U.clone(element);
    var byKey = {};
    element.content.slices.forEach(function (p) { byKey[p.sliceKey] = p; });
    var kept = {}, slices = [], bindings = next.bindings.slice(), styles = U.clone(next.style.sliceStyles || {});
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      var label = String(r.label || '').trim();
      if (!label) return { ok: false, message: 'Part ' + (i + 1) + ' : nom attendu.' };
      if (label.length > LABEL_MAX) return { ok: false, message: 'Part ' + (i + 1) + ' : ' + LABEL_MAX + ' caractères au plus.' };
      var value = r.linked ? byKey[r.sliceKey].value : (r.typed ? parseNumber(r.value) : r.value);
      if (!r.linked && value !== null && (typeof value !== 'number' || isNaN(value) || value < 0)) {
        return { ok: false, message: 'Part « ' + label + ' » : valeur positive attendue (ex. 12,5), ou vide.' };
      }
      var slice;
      if (r.isNew) {
        var b = { bindingId: U.createId('binding'), role: 'cell', label: label, seriesId: null, universeId: null };
        bindings.push(b);
        slice = { sliceKey: r.sliceKey, label: label, value: value, bindingId: b.bindingId };
        styles[r.sliceKey] = { color: C.CHART_PALETTE[i % C.CHART_PALETTE.length] };
      } else {
        slice = U.clone(byKey[r.sliceKey]);
        slice.label = label;
        slice.value = value;
      }
      kept[r.sliceKey] = true;
      slices.push(slice);
    }
    // parts supprimées : leur liaison (forcément vide : une part reliée n'est pas supprimable) et leur couleur
    element.content.slices.forEach(function (p) {
      if (kept[p.sliceKey]) return;
      if (p.bindingId) bindings = bindings.filter(function (b) { return b.bindingId !== p.bindingId; });
      delete styles[p.sliceKey];
    });
    next.content.slices = slices;
    next.bindings = bindings;
    next.style.sliceStyles = styles;
    return { ok: true, value: next };
  }
  /** drafts : {seriesKey: { locked, dirty, rows: [{x, y, date, typed}] }} ; removed / added : seriesKey. */
  function buildScatter(element, drafts, removed, added) {
    var next = U.clone(element), ops = DM.workspace.ops07;
    for (var k = 0; k < removed.length + added.length; k++) {
      var r0 = k < removed.length ? ops.removeSeries(next, removed[k]) : ops.addSeries(next, { seriesKey: added[k - removed.length] });
      if (!r0.ok) return { ok: false, message: r0.message };
      next = r0.replace;
    }
    for (var si = 0; si < next.content.series.length; si++) {
      var s = next.content.series[si];
      var d = drafts[s.seriesKey];
      if (d.locked || !d.dirty) continue;   // série reliée ou inchangée : points d'origine conservés tels quels
      var pts = [];
      for (var i = 0; i < d.rows.length; i++) {
        var r = d.rows[i];
        var x = typeof r.x === 'number' && !r.typed ? r.x : parseNumber(r.x);
        var y = typeof r.y === 'number' && !r.typed ? r.y : parseNumber(r.y);
        var date = String(r.date || '').trim();
        if (x === null && y === null && !date) continue;   // ligne vide : ignorée
        var where = (s.label || s.seriesKey) + ', point ' + (i + 1);
        if (typeof x !== 'number' || isNaN(x) || typeof y !== 'number' || isNaN(y)) return { ok: false, message: where + ' : X et Y numériques attendus (ex. 12,4).' };
        if (date && !validDate(date)) return { ok: false, message: where + ' : date AAAA-MM-JJ attendue, ou vide.' };
        var p = { x: x, y: y };
        if (date) p.date = date;
        pts.push(p);
      }
      s.cachedPoints = pts;
    }
    return { ok: true, value: next };
  }

  /* --- Camembert et anneau ------------------------------------------------------------------ */
  function pieEditor(element, ui) {
    var linked = linkedIds(element);
    var rows = element.content.slices.map(function (p) {
      return { sliceKey: p.sliceKey, label: p.label, value: p.value, bindingId: p.bindingId, linked: !!(p.bindingId && linked[p.bindingId]), isNew: false };
    });
    var seq = rows.reduce(function (m, r) { var n = parseInt(String(r.sliceKey).replace(/\D/g, ''), 10); return isNaN(n) ? m : Math.max(m, n); }, 0);
    ui.note.textContent = 'Une ligne par part ; valeur positive ou vide (part sans valeur). Les parts reliées à une donnée (cadenas) gardent la valeur du DataLoader.';
    var add = button('Ajouter une part');
    ui.tools.appendChild(add);
    var tbody = el('tbody');
    var table = el('table', 'dm-cde-table');
    var head = el('tr');
    ['', 'Nom de la part', 'Valeur', ''].forEach(function (t) { head.appendChild(el('th', null, t)); });
    var thead = el('thead');
    thead.appendChild(head);
    table.appendChild(thead);
    table.appendChild(tbody);
    ui.body.appendChild(table);

    function draw() {
      tbody.textContent = '';
      rows.forEach(function (r, i) {
        var tr = el('tr', r.linked ? 'dm-cde-row--linked' : null);
        var sw = el('td');
        var swatch = el('span', 'dm-panel-swatch');
        swatch.style.background = ((element.style.sliceStyles || {})[r.sliceKey] || {}).color || C.CHART_PALETTE[i % C.CHART_PALETTE.length];
        sw.appendChild(swatch);
        var name = input('text', r.label, 'Nom de la part ' + (i + 1));
        name.maxLength = LABEL_MAX;
        name.addEventListener('input', function () { r.label = name.value; });
        var val = input('number', r.value, 'Valeur de la part ' + (i + 1));
        val.disabled = r.linked;
        val.addEventListener('input', function () { r.value = val.value; r.typed = true; });
        var tdName = el('td'); tdName.appendChild(name);
        var tdVal = el('td'); tdVal.appendChild(val);
        var tdAct = el('td');
        if (r.linked) { var lock = el('span', 'dm-cde-lock'); lock.innerHTML = LOCK_SVG + 'reliée'; tdAct.appendChild(lock); }
        else {
          var del = button('Supprimer');
          del.setAttribute('aria-label', 'Supprimer la part ' + (r.label || i + 1));
          del.disabled = rows.length <= 1;
          del.addEventListener('click', function () { rows.splice(rows.indexOf(r), 1); draw(); });
          tdAct.appendChild(del);
        }
        [sw, tdName, tdVal, tdAct].forEach(function (td) { tr.appendChild(td); });
        tbody.appendChild(tr);
      });
      add.disabled = rows.length >= MAX_PARTS;
      add.title = rows.length >= MAX_PARTS ? MAX_PARTS + ' parts au plus.' : 'Ajouter une part (valeur à saisir)';
    }
    add.addEventListener('click', function () {
      seq += 1;
      rows.push({ sliceKey: 'p' + seq, label: 'Nouvelle part', value: null, bindingId: null, linked: false, isNew: true, typed: true });
      draw();
      var inputs = tbody.querySelectorAll('input');
      if (inputs.length) inputs[inputs.length - 2].focus();
    });
    draw();

    return function build() { return buildPie(element, rows); };
  }

  /* --- Nuage de points XY ---------------------------------------------------------------------- */
  function scatterEditor(element, ui) {
    var linked = linkedIds(element);
    var drafts = {};
    element.content.series.forEach(function (s) {
      drafts[s.seriesKey] = {
        locked: !!(linked[s.bindingId] || (s.xSource && s.xSource.bindingId && linked[s.xSource.bindingId])),
        rows: s.cachedPoints.map(function (p) { return { x: p.x, y: p.y, date: p.date || '' }; }), dirty: false
      };
    });
    // T05.27 : séries du brouillon (ajout / suppression appliqués avec « Appliquer » par les opérations ops07)
    var order = element.content.series.map(function (s) { return { seriesKey: s.seriesKey, label: s.label }; });
    var added = [], removed = [];
    var current = element.content.series[0].seriesKey;
    ui.note.textContent = 'Un point par ligne : X et Y numériques ; date facultative (AAAA-MM-JJ), utile pour retrouver l\'origine d\'un point. Une série reliée à des données (cadenas) n\'est pas modifiable ici.';
    var pick = el('select', 'dm-ui-select');
    pick.setAttribute('aria-label', 'Série à modifier');
    pick.addEventListener('change', function () { current = pick.value; draw(); });
    ui.tools.appendChild(pick);
    var add = button('Ajouter un point');
    ui.tools.appendChild(add);
    var addSeries = button('Ajouter une série'), delSeries = button('Supprimer la série');
    ui.tools.appendChild(addSeries);
    ui.tools.appendChild(delSeries);
    function fillPick() {
      pick.textContent = '';
      order.forEach(function (s) {
        var o = el('option', null, (s.label || s.seriesKey) + (drafts[s.seriesKey].locked ? ' (reliée)' : ''));
        o.value = s.seriesKey;
        pick.appendChild(o);
      });
      pick.value = current;
      pick.hidden = order.length < 2;
      addSeries.disabled = order.length >= C.LIMITS.chartMaxSeries;
      addSeries.title = addSeries.disabled ? 'Limite atteinte : ' + C.LIMITS.chartMaxSeries + ' séries au plus.' : 'Nouvelle série libre (sans point)';
    }
    addSeries.addEventListener('click', function () {
      if (order.length >= C.LIMITS.chartMaxSeries) return;
      var key = DM.workspace.ops07.freshSeriesKey(order, element.content.series.map(function (s) { return s.seriesKey; }).concat(added));
      added.push(key);
      order.push({ seriesKey: key, label: 'Série ' + key.slice(1) });
      drafts[key] = { locked: false, rows: [], dirty: true };
      current = key;
      ui.say('Série « Série ' + key.slice(1) + ' » ajoutée (en attente) : saisissez ses points.', 'info');
      draw();
    });
    delSeries.addEventListener('click', function () {
      var why = drafts[current].locked ? DM.workspace.ops07.seriesRemoveReason(element, current)
        : order.length <= 1 ? 'Un graphique garde au moins une série.' : null;
      if (why) { ui.say(why); return; }
      var name = order.filter(function (s) { return s.seriesKey === current; })[0].label;
      var at = added.indexOf(current);
      if (at >= 0) added.splice(at, 1); else removed.push(current);
      order = order.filter(function (s) { return s.seriesKey !== current; });
      current = order[0].seriesKey;
      ui.say('Série « ' + name + ' » supprimée (en attente) : « Appliquer » pour confirmer.', 'info');
      draw();
    });
    var lockNote = el('p', 'dm-cde-note');
    ui.body.appendChild(lockNote);
    var table = el('table', 'dm-cde-table');
    var thead = el('thead');
    var head = el('tr');
    ['X', 'Y', 'Date (facultative)', ''].forEach(function (t) { head.appendChild(el('th', null, t)); });
    thead.appendChild(head);
    table.appendChild(thead);
    var tbody = el('tbody');
    table.appendChild(tbody);
    ui.body.appendChild(table);

    function draw() {
      var d = drafts[current];
      fillPick();
      tbody.textContent = '';
      lockNote.innerHTML = d.locked ? LOCK_SVG + 'Série reliée : ses points viennent des données.' : '';
      add.disabled = d.locked;
      d.rows.forEach(function (r, i) {
        var tr = el('tr', d.locked ? 'dm-cde-row--linked' : null);
        [['x', 'number', 'X du point ' + (i + 1)], ['y', 'number', 'Y du point ' + (i + 1)], ['date', 'text', 'Date du point ' + (i + 1)]].forEach(function (c) {
          var td = el('td');
          var inp = input(c[1], r[c[0]], c[2]);
          if (c[0] === 'date') inp.placeholder = 'AAAA-MM-JJ';
          inp.disabled = d.locked;
          inp.addEventListener('input', function () { r[c[0]] = inp.value; r.typed = true; d.dirty = true; });
          td.appendChild(inp);
          tr.appendChild(td);
        });
        var tdAct = el('td');
        if (!d.locked) {
          var del = button('Supprimer');
          del.setAttribute('aria-label', 'Supprimer le point ' + (i + 1));
          del.addEventListener('click', function () { d.rows.splice(d.rows.indexOf(r), 1); d.dirty = true; draw(); });
          tdAct.appendChild(del);
        }
        tr.appendChild(tdAct);
        tbody.appendChild(tr);
      });
    }
    add.addEventListener('click', function () {
      var d = drafts[current];
      d.rows.push({ x: '', y: '', date: '', typed: true });
      d.dirty = true;
      draw();
      var inputs = tbody.querySelectorAll('input');
      if (inputs.length >= 3) inputs[inputs.length - 3].focus();
    });
    if (ui.addSeries) addSeries.click(); else draw();

    return function build() { return buildScatter(element, drafts, removed, added); };
  }

  /* --- Boîte ------------------------------------------------------------------------------------------ */
  function open(opts) {
    var element = opts.element;
    var type = element.content.chartType;
    var overlay = el('div', 'dm-workspace-overlay');
    var box = el('div', 'dm-workspace-dialog dm-workspace-dialog--sheet dm-cde');
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-labelledby', 'dm-cde-title');
    var head = el('div', 'dm-workspace-dialog__head');
    var half = type === 'doughnut' && element.style.pie && element.style.pie.arc === 'half';   // P6-15
    var title = el('h2', 'dm-workspace-dialog__title', (type === 'scatter' ? 'Points du nuage — ' : 'Parts du ' + (type === 'pie' ? 'camembert' : half ? 'demi-anneau' : 'graphique en anneau') + ' — ') + (element.name || 'Graphique'));
    title.id = 'dm-cde-title';
    head.appendChild(title);
    box.appendChild(head);
    var body = el('div', 'dm-workspace-sheet');
    var note = el('p', 'dm-cde-note');
    var tools = el('div', 'dm-workspace-sheet__tools');
    var scroll = el('div', 'dm-cde-body');
    var msg = el('p', 'dm-cde-msg');
    msg.setAttribute('role', 'alert');
    body.appendChild(note);
    body.appendChild(tools);
    body.appendChild(scroll);
    body.appendChild(msg);
    box.appendChild(body);
    var foot = el('div', 'dm-workspace-dialog__foot');
    var cancel = button('Annuler');
    var apply = button('Appliquer', 'dm-ui-btn--primary');
    foot.appendChild(cancel);
    foot.appendChild(apply);
    box.appendChild(foot);
    overlay.appendChild(box);

    var build = (type === 'scatter' ? scatterEditor : pieEditor)(element, { note: note, tools: tools, body: scroll,
      addSeries: !!opts.addSeries, say: function (text, tone) { msg.className = 'dm-cde-msg' + (tone ? ' dm-cde-msg--' + tone : ''); msg.textContent = text || ''; } });
    var closed = false;
    function close() {
      if (closed) return;
      closed = true;
      document.removeEventListener('keydown', onKey, true);
      if (overlay.parentNode) overlay.parentNode.removeChild(overlay);
      if (typeof opts.onClose === 'function') opts.onClose();
    }
    function doApply() {
      var b = build();
      msg.className = 'dm-cde-msg';
      if (!b.ok) { msg.textContent = b.message; return; }
      var r = opts.replace(b.value);
      if (r && r.ok === false) { msg.textContent = (r.error && r.error.message) || 'Modification refusée.'; return; }
      close();
    }
    function onKey(e) {
      if (closed) return;
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
      else if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); e.stopPropagation(); doApply(); }
    }
    cancel.addEventListener('click', close);
    apply.addEventListener('click', doApply);
    document.addEventListener('keydown', onKey, true);
    (opts.container || document.body).appendChild(overlay);
    var first = box.querySelector('input:not([disabled]), button:not([disabled])');
    if (first) first.focus();
    return { close: close };
  }

  DM.workspace = DM.workspace || {};
  DM.workspace.chartData = Object.freeze({ open: open, parseNumber: parseNumber, buildPie: buildPie, buildScatter: buildScatter,
    linkedIds: linkedIds });
})(window.DeckMaker = window.DeckMaker || {});
