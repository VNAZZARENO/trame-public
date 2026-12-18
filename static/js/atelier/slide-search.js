/* ==========================================================================
   DECK MAKER — Rechercher et remplacer dans les slides (T05.16)
   Lot Agent 2 « tableaux et sélection », branche agent2/tableaux-selection.
   Rôle prévu : Textes multistyles, titres et libellés, cellules de tableau non reliées ; styles et liaisons préservés.
   À ne pas confondre avec la recherche du catalogue financier (TASK 06).
   Recherche littérale, plages multistyles et cellules reliées explicitement protégées.
   Commandes du ruban : DM.workspace.ribbonCommandMap (protocole de l'Agent 1, voir la passation).
   ========================================================================== */
(function (DM) {
  'use strict';
  DM.workspace = DM.workspace || {};
  var U = DM.utils;
  function records(project) {
    var out = [];
    project.slides.forEach(function (s, si) { s.elements.forEach(function (e) {
      function add(path, text, protectedCell, paragraph) {
        if (typeof text === 'string') out.push({ slideId: s.slideId, slideIndex: si, elementId: e.elementId,
          path: path, text: text, protected: !!protectedCell, paragraph: paragraph });
      }
      var linked = function (id) { return (e.bindings || []).some(function (b) { return b.bindingId === id && b.seriesId; }); };
      add('name', e.name); add('description', e.description);
      if (e.kind === 'text') e.content.paragraphs.forEach(function (p, pi) { add('content.paragraphs', DM.workspace.textModel.paraText(p), false, pi); });
      if (e.kind === 'image') add('content.alt', e.content.alt);
      if (e.kind === 'table') {
        // P5 : intitulés de colonne (columns[].header) non affichés : ni trouvés ni remplacés
        e.content.rows.forEach(function (r) { Object.keys(r.cells).forEach(function (ck) {
          var cell = r.cells[ck]; add('content.rows.@' + r.rowKey + '.cells.' + ck + '.value', cell.value, linked(cell.bindingId));
        }); });
      }
      if (e.kind === 'chart') {
        add('style.title', e.style.title);
        (e.content.series || []).forEach(function (c) { add('content.series.@' + c.seriesKey + '.label', c.label); });
        (e.content.slices || []).forEach(function (c) { add('content.slices.@' + c.sliceKey + '.label', c.label); });
        ['axisX', 'axisY', 'axisY2'].forEach(function (k) { if (e.style[k]) add('style.' + k + '.title', e.style[k].title); });
      }
    }); });
    return out;
  }
  function expression(query, options) {
    return new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), options && options.caseSensitive ? 'gu' : 'giu');
  }
  function find(project, query, options) {
    if (typeof query !== 'string' || !query.length || query.length > 20000) return [];
    var out = [];
    records(project).forEach(function (r) {
      var re = expression(query, options), m;
      while ((m = re.exec(r.text))) out.push(Object.assign({}, r, { start: m.index, length: m[0].length }));
    });
    return out;
  }
  function same(a, b) { return a.slideId === b.slideId && a.elementId === b.elementId && a.path === b.path && a.paragraph === b.paragraph && a.start === b.start && a.length === b.length; }
  function replaceRuns(paragraph, start, length, replacement) {
    var offset = 0, before = [], after = [], style = {}, end = start + length, found = false;
    paragraph.runs.forEach(function (r) {
      var a = offset, b = offset + r.text.length;
      if (start >= a && start < b && !found) { style = U.clone(r.style); found = true; }
      // TASK 42 : un passage entier hors du résultat est repris tel quel, champ numérique compris
      if (b <= start) before.push(U.clone(r));
      else if (a < start) before.push({ text: r.text.slice(0, start - a), style: U.clone(r.style) });
      if (a >= end) after.push(U.clone(r));
      else if (b > end) after.push({ text: r.text.slice(end - a), style: U.clone(r.style) });
      offset = b;
    });
    paragraph.runs = before.concat(replacement ? [{ text: replacement, style: style }] : [], after);
    if (!paragraph.runs.length) paragraph.runs = [{ text: '', style: {} }];
  }
  function touchesField(paragraph, start, length) {
    var offset = 0;
    return paragraph.runs.some(function (r) { var a = offset; offset += r.text.length; return r.field && a < start + length && offset > start; });
  }
  function replace(project, query, replacement, options, only) {
    if (typeof replacement !== 'string' || /\r/.test(replacement)) return { ok: false, message: 'Texte de remplacement invalide.' };
    var hits = find(project, query, options), d = U.clone(project), count = 0, protectedCount = 0, touchedTexts = {};
    // Positions calculées sur le même instantané ; remplacements de droite à gauche sans décaler les autres résultats.
    hits.slice().reverse().forEach(function (hit) {
      if (only && !same(hit, only)) return;
      var e = U.findElement(d, hit.elementId).element;
      if (hit.protected || (hit.paragraph !== undefined && touchesField(e.content.paragraphs[hit.paragraph], hit.start, hit.length))) { protectedCount++; return; }
      if (hit.paragraph !== undefined) {
        replaceRuns(e.content.paragraphs[hit.paragraph], hit.start, hit.length, replacement);
        touchedTexts[e.elementId] = true;
      } else {
        var old = U.getAtPath(e, hit.path), next = old.slice(0, hit.start) + replacement + old.slice(hit.start + hit.length);
        var parts = hit.path.split('.'), tail = parts.pop(), parent = U.getAtPath(e, parts.join('.'));
        if (!parts.length) parent = e;
        parent[tail] = next;
      }
      count++;
    });
    d.slides.forEach(function (s) { s.elements.forEach(function (e) {
      if (touchedTexts[e.elementId]) { e.content.paragraphs = U.text.normalize(e.content.paragraphs); e.content.text = U.text.toPlainText(e.content.paragraphs); }
    }); });
    var valid = U.validateProject(d);
    if (!valid.ok) return { ok: false, message: 'Remplacement refusé par le contrat POC-2 : ' + valid.errors.join(' ; ') };
    return { ok: true, project: d, count: count, protectedCount: protectedCount };
  }
  var SHOWN = 500;   // résultats listés au plus ; la navigation Précédent / Suivant les parcourt tous
  function mount(root, api) {
    var pane = null, query, replacement, sensitive, results, status, counter, chosen = null, stamp = '', hits = [], index = -1;
    var opener = null;   // TASK 28 : ce qui avait le focus à l'ouverture (bouton du ruban, objet de la slide…)
    function close() {
      if (pane) pane.remove();
      pane = null;
      // TASK 28 : le focus revient d'où l'on venait s'il est encore affiché ; sinon à l'objet sélectionné (comme avant)
      var o = opener;
      opener = null;
      if (o && o !== document.body && o.isConnected && o.getClientRects().length) o.focus({ preventScroll: true });
      else api.focus();
    }
    function field(label, type) {
      var box = document.createElement('label'), n = document.createElement('input');
      box.textContent = label; n.type = type || 'text'; n.setAttribute('aria-label', label); box.appendChild(n); pane.appendChild(box); return n;
    }
    function button(label, run) {
      var b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.addEventListener('click', run); pane.appendChild(b); return b;
    }
    /** T05.16 : résultat courant (Précédent / Suivant, Entrée, clic dans la liste) : marqué, montré sur la slide. */
    function show(i, locate) {   // i : position (bouclée sur la liste) ; null : aucun résultat courant
      index = hits.length && i !== null ? (i % hits.length + hits.length) % hits.length : -1;
      chosen = index >= 0 ? hits[index] : null;
      counter.textContent = hits.length ? (index >= 0 ? index + 1 : '–') + ' / ' + hits.length : 'Aucun résultat';
      results.querySelectorAll('button').forEach(function (x, k) {
        if (k === index) { x.setAttribute('aria-pressed', 'true'); if (x.scrollIntoView) x.scrollIntoView({ block: 'nearest' }); } else x.removeAttribute('aria-pressed');
      });
      if (chosen && locate) api.locate(chosen);
    }
    function refresh(force) {
      if (!pane) return;
      var p = api.project(), sig = JSON.stringify(p);
      if (!force && stamp === sig) return;
      stamp = sig;
      var previous = chosen;
      hits = find(p, query.value, { caseSensitive: sensitive.checked });
      results.textContent = '';
      status.textContent = hits.length + ' résultat(s), dont ' + hits.filter(function (h) { return h.protected; }).length + ' protégé(s). Remplacement : style du premier caractère, styles voisins conservés.';
      hits.slice(0, SHOWN).forEach(function (h, k) {
        var b = document.createElement('button'); b.type = 'button';
        b.textContent = 'Slide ' + (h.slideIndex + 1) + ' · ' + h.text.slice(Math.max(0, h.start - 24), h.start + h.length + 40) + (h.protected ? ' · liaison protégée' : '');
        b.addEventListener('click', function () { show(k, true); }); results.appendChild(b);
      });
      if (hits.length > SHOWN) status.textContent += ' Les ' + SHOWN + ' premiers sont listés ; Précédent / Suivant les parcourent tous.';
      // le résultat courant reste le même s'il existe encore ; sinon, aucun (une nouvelle recherche repart du début)
      var keep = previous ? hits.map(function (h) { return same(h, previous); }).indexOf(true) : -1;
      show(keep >= 0 ? keep : null, false);
    }
    function step(dir) { show(index < 0 ? (dir > 0 ? 0 : -1) : index + dir, true); }
    function apply(all) {
      api.finishEdit();
      var at = index;
      var r = replace(api.project(), query.value, replacement.value, { caseSensitive: sensitive.checked }, all ? null : chosen || find(api.project(), query.value, { caseSensitive: sensitive.checked })[0]);
      if (!r.ok) { api.toast(r.message, 'warning'); return; }
      if (r.count) api.commitElements(function (d) { d.slides = r.project.slides; }, 'slide-replace');
      api.toast(r.count + ' remplacement(s) ; ' + r.protectedCount + ' résultat(s) protégé(s).', 'info');
      chosen = null;
      refresh(true);
      // comme PowerPoint : après « Remplacer ce résultat », le résultat suivant devient le résultat courant
      if (!all && hits.length) show(Math.max(0, Math.min(at, hits.length - 1)) + (r.count ? 0 : 1), true);
    }
    function open() {
      api.finishEdit();
      if (pane) { query.focus(); return; }
      opener = document.activeElement;
      pane = document.createElement('aside'); pane.className = 'dm-workspace-lot2-panel'; pane.setAttribute('aria-label', 'Rechercher et remplacer');
      var title = document.createElement('h2'); title.textContent = 'Rechercher et remplacer'; pane.appendChild(title);
      query = field('Rechercher dans les slides'); replacement = field('Remplacer par'); sensitive = field('Respecter la casse', 'checkbox');
      // T05.16 : navigation entre les résultats (Entrée : suivant ; Maj + Entrée : précédent, dans le champ de recherche)
      var nav = document.createElement('div'); nav.className = 'dm-workspace-lot2-nav'; pane.appendChild(nav);
      [['Résultat précédent', '◀ Précédent', -1], ['Résultat suivant', 'Suivant ▶', 1]].forEach(function (d) {
        var b = document.createElement('button'); b.type = 'button'; b.textContent = d[1]; b.setAttribute('aria-label', d[0]);
        b.addEventListener('click', function () { step(d[2]); }); nav.appendChild(b);
      });
      counter = document.createElement('span'); counter.className = 'dm-workspace-lot2-counter'; counter.setAttribute('aria-live', 'polite'); nav.appendChild(counter);
      query.addEventListener('keydown', function (e) {
        if (e.key !== 'Enter') return;
        e.preventDefault();
        step(e.shiftKey ? -1 : 1);
      });
      button('Remplacer ce résultat', function () { apply(false); });
      button('Remplacer tout', function () { apply(true); });
      status = document.createElement('p'); status.setAttribute('role', 'status'); pane.appendChild(status);
      results = document.createElement('div'); results.className = 'dm-workspace-lot2-results'; pane.appendChild(results);
      // TASK 28 : « Fermer la recherche » en bas à droite, toujours visible (pied collant, même avec une longue liste)
      var foot = document.createElement('div'); foot.className = 'dm-workspace-lot2-foot'; pane.appendChild(foot);
      var x = document.createElement('button'); x.type = 'button'; x.className = 'dm-workspace-lot2-close';
      x.textContent = 'Fermer la recherche'; x.title = 'Fermer la recherche (Échap)'; x.addEventListener('click', close); foot.appendChild(x);
      query.addEventListener('input', function () { refresh(true); }); sensitive.addEventListener('change', function () { refresh(true); });
      pane.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.stopPropagation(); close(); } });
      root.appendChild(pane); refresh(true); query.focus();
    }
    return { open: open, refresh: refresh, destroy: function () { if (pane) pane.remove(); pane = null; } };
  }
  var map = DM.workspace.ribbonCommandMap = DM.workspace.ribbonCommandMap || {};
  map.find = { label: 'Rechercher', icon: 'edit', run: function (api) { api.search(); } };
  map.replace = { label: 'Remplacer', icon: 'edit', run: function (api) { api.search(); } };
  DM.workspace.slideSearch = Object.freeze({ find: find, replace: replace, mount: mount });
})(window.DeckMaker = window.DeckMaker || {});
