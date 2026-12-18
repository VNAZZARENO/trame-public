/* ==========================================================================
   DECK MAKER — Volet Sélection (T05.17)
   Lot Agent 2 « tableaux et sélection » ; repris pour T05.17 / T05.18 (volet ancré dans le panneau de droite).
   Rôle : liste des objets de la slide dans l'ordre de superposition (premier plan en haut) ; sélection d'un objet
   recouvert ou difficile à cliquer ; Ctrl + clic pour plusieurs objets.
   L'hôte (Workspace) fournit le conteneur (api.paneHost : la colonne du panneau de droite, la slide se réajuste)
   et la fermeture (api.closePane). Aucun accès au modèle : lecture par api.slide() / api.selection().
   Commandes du ruban : DM.workspace.ribbonCommandMap (protocole de l'Agent 1, voir la passation).
   ========================================================================== */
(function (DM) {
  'use strict';
  DM.workspace = DM.workspace || {};
  var KIND_LABELS = { text: 'Zone de texte', table: 'Tableau', chart: 'Graphique', shape: 'Forme', image: 'Image' };
  var CHART_LABELS = { line: 'courbes', column: 'histogramme', bar: 'barres', area: 'aires', pie: 'camembert', doughnut: 'anneau', halfDoughnut: 'demi-anneau', scatter: 'nuage de points' };

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function typeLabel(e) {
    var k = KIND_LABELS[e.kind] || e.kind;
    var ops = DM.workspace.ops07, type = e.kind === 'chart' && e.content ? (ops ? ops.chartTypeOf(e) : e.content.chartType) : null;
    return CHART_LABELS[type] ? k + ' (' + CHART_LABELS[type] + ')' : k;
  }

  function mount(root, api) {
    var pane = null, list = null, count = null, tools = null, foot = null, collapsed = {}, lastSig = null;   // collapsed : groupes repliés (affichage seul)
    function close() {
      if (typeof api.closePane === 'function') api.closePane(); else destroy();
    }
    function items() { return pane ? Array.prototype.slice.call(pane.querySelectorAll('[data-selection-id]')) : []; }
    function build() {
      pane = el('aside', 'dm-workspace-lot2-panel dm-selpane');
      pane.setAttribute('aria-label', 'Volet de sélection');
      var head = el('div', 'dm-selpane__head');
      head.appendChild(el('h2', 'dm-selpane__title', 'Volet de sélection'));
      var x = el('button', 'dm-selpane__close', '×');
      x.type = 'button';
      x.setAttribute('aria-label', 'Fermer le volet de sélection');
      x.title = 'Fermer le volet de sélection (Échap)';
      x.addEventListener('click', close);
      head.appendChild(x);
      pane.appendChild(head);
      pane.appendChild(el('p', 'dm-selpane__hint', 'Du premier plan à l’arrière-plan. Clic : sélectionner ; Ctrl + clic : ajouter ou retirer de la sélection ; flèches : parcourir la liste.'));
      count = el('p', 'dm-selpane__count');
      count.setAttribute('aria-live', 'polite');
      pane.appendChild(count);
      // P8-06 (POC « Volet de sélection ») : Grouper, Dissocier, Avancer, Reculer — commandes existantes du Workspace
      tools = el('div', 'dm-selpane__tools');
      [['group', 'Grouper', 'Grouper la sélection (Ctrl + G)', function () { api.group('group'); }],
       ['ungroup', 'Dissocier', 'Dissocier le groupe (Ctrl + Maj + G)', function () { api.group('ungroup'); }],
       ['forward', '↑', 'Avancer vers le premier plan', function () { api.reorder('forward'); }],
       ['backward', '↓', 'Reculer vers l’arrière-plan', function () { api.reorder('backward'); }]].forEach(function (d) {
        var b = el('button', 'dm-selpane__tool dm-selpane__tool--' + d[0], d[1]);
        b.type = 'button'; b.title = d[2]; b.setAttribute('aria-label', d[2]); b.setAttribute('data-selpane-tool', d[0]);
        b.addEventListener('click', d[3]);
        tools.appendChild(b);
      });
      pane.appendChild(tools);
      list = el('ol', 'dm-selpane__list');
      list.setAttribute('aria-label', 'Objets de la slide');
      pane.appendChild(list);
      foot = el('p', 'dm-selpane__foot');
      pane.appendChild(foot);
      // Les touches du volet ne s'appliquent pas à la slide (Suppr, flèches…) ; Ctrl+S, Ctrl+Z et Ctrl+Y remontent.
      pane.addEventListener('keydown', function (ev) {
        var mod = ev.ctrlKey || ev.metaKey, key = ev.key.length === 1 ? ev.key.toLowerCase() : ev.key;
        if (ev.target && ev.target.tagName === 'INPUT') { ev.stopPropagation(); return; }   // P8-06 : renommage d'un groupe
        if (mod && (key === 's' || key === 'z' || key === 'y' || key === 'g')) return;   // P8-06 : Ctrl+G / Ctrl+Maj+G remontent
        if (key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); close(); return; }
        var all = items(), i = all.indexOf(document.activeElement);
        var to = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: all.length - 1 }[key];
        if (to !== undefined && i !== -1 && all.length) { ev.preventDefault(); all[Math.max(0, Math.min(all.length - 1, to))].focus(); }
        else if (mod && key === 'a') { ev.preventDefault(); api.select(api.slide().elements.map(function (e) { return e.elementId; })); }
        ev.stopPropagation();
      });
    }
    function refresh() {
      if (!pane) return;
      var focused = document.activeElement && pane.contains(document.activeElement) ? document.activeElement.getAttribute('data-selection-id') : null;
      var elements = api.slide().elements, ids = api.selection().map(function (e) { return e.elementId; });
      var primary = typeof api.primary === 'function' ? api.primary() : ids[ids.length - 1];
      // P8-06 : groupes (un seul niveau dans le modèle actuel : membres contigus d'un même groupId)
      var gsel = typeof api.selectedGroup === 'function' ? api.selectedGroup() : null, member = typeof api.member === 'function' ? api.member() : null;
      var gids = [];
      elements.forEach(function (e) { if (e.groupId && gids.indexOf(e.groupId) === -1) gids.push(e.groupId); });
      // liste inchangée : pas de reconstruction (un double-clic de renommage garde son nœud)
      var sig = JSON.stringify([elements.map(function (e) { return [e.elementId, e.name, e.groupId, e.groupName, e.locked, typeLabel(e), (e.bindings || []).some(function (x) { return x && x.seriesId; })]; }),
        ids, primary, gsel, member, collapsed, gids.map(function (g) { return api.groupLabel(g); })]);
      if (sig === lastSig && list.firstChild) return;
      lastSig = sig;
      var count1 = el('span', null, elements.length + ' objet' + (elements.length > 1 ? 's' : '') + ' sur la slide · ' +
        (ids.length ? ids.length + ' sélectionné' + (ids.length > 1 ? 's' : '') : 'aucune sélection'));
      count.textContent = '';
      count.appendChild(count1);
      if (gids.length) count.appendChild(el('span', 'dm-selpane__count-groups', gids.length + ' groupe' + (gids.length > 1 ? 's' : '')));
      if (tools) tools.querySelectorAll('[data-selpane-tool]').forEach(function (b) {
        var k = b.getAttribute('data-selpane-tool'), off = k === 'group' ? ids.length < 2 || !!gsel : k === 'ungroup' ? !gsel : !ids.length;
        b.disabled = off; b.classList.toggle('dm-selpane__tool--enabled', !off && (k === 'group' || k === 'ungroup'));
      });
      if (foot) foot.textContent = gsel ? '« ' + api.groupLabel(gsel) + ' » · ' + ids.length + ' objets. Déplacez le groupe sur la slide, Dissocier (Ctrl + Maj + G) ou double-clic sur son nom pour le renommer. Double-clic sur un objet : le modifier seul.'
        : member ? 'Objet modifié seul, sans dissocier son groupe. Échap : revenir au groupe.'
        : ids.length > 1 ? ids.length + ' éléments sélectionnés. Grouper ou Ctrl + G pour les rassembler, sans changer leur ordre de superposition.'
        : 'Les groupes sont signalés en violet ; leurs objets se déplient dessous. Double-clic sur un groupe pour le renommer.';
      list.textContent = '';
      if (!elements.length) { list.appendChild(el('li', 'dm-selpane__empty', 'Aucun objet sur cette slide.')); return; }
      function itemFor(e, child) {
        var li = el('li'), b = el('button', 'dm-selpane__item' + (child ? ' dm-selpane__item--child' : ''));
        b.type = 'button';
        b.setAttribute('data-selection-id', e.elementId);
        b.setAttribute('aria-pressed', String(child ? member === e.elementId : ids.indexOf(e.elementId) !== -1));
        if ((child ? member === e.elementId : e.elementId === primary) && ids.length) b.setAttribute('aria-current', 'true');
        if (child) b.appendChild(el('span', 'dm-selpane__dot'));
        b.appendChild(el('span', 'dm-selpane__name', e.name || e.elementId));
        b.appendChild(el('span', 'dm-selpane__meta', child ? 'Dans le groupe' : typeLabel(e)));
        if ((e.bindings || []).some(function (x) { return x && x.seriesId; })) b.appendChild(el('span', 'dm-selpane__chip', 'données reliées'));
        if (e.locked) b.appendChild(el('span', 'dm-selpane__chip dm-selpane__chip--lock', 'verrouillé'));
        b.title = (e.name || e.elementId) + ' — ' + typeLabel(e) + (e.locked ? ', verrouillé' : '') +
          (child ? '. Clic : sélectionner le groupe ; double-clic : modifier cet objet seul.' : '. Ctrl + clic : ajouter ou retirer de la sélection.');
        b.addEventListener('click', function (ev) {
          if (ev.ctrlKey || ev.metaKey) api.toggle(e.elementId); else api.select([e.elementId]);   // membre : groupe entier (expandGroups)
        });
        if (child) b.addEventListener('dblclick', function () { api.selectMember(e.elementId); });
        // P10-06 : renommer l'objet (nom technique) — double-clic sur son nom (objet hors groupe) ou F2 (tous) ; Entrée valide, Échap annule
        function rename() {
          var name = b.querySelector('.dm-selpane__name');
          if (!name || !api.renameElement) return;
          var field = el('input', 'dm-selpane__rename');
          field.type = 'text'; field.value = e.name || ''; field.maxLength = 120; field.setAttribute('aria-label', 'Nom de l’objet');
          name.replaceWith(field); field.focus(); field.select();
          var done = false;
          function finish(save) { if (done) return; done = true; if (save) api.renameElement(e.elementId, field.value); lastSig = null; refresh(); }
          field.addEventListener('keydown', function (ev) { ev.stopPropagation(); if (ev.key === 'Enter') { ev.preventDefault(); finish(true); } else if (ev.key === 'Escape') { ev.preventDefault(); finish(false); } });
          field.addEventListener('blur', function () { finish(true); });
          field.addEventListener('click', function (ev) { ev.stopPropagation(); });
        }
        if (!child) b.addEventListener('dblclick', function (ev) { if (ev.target.classList && ev.target.classList.contains('dm-selpane__name')) { ev.stopPropagation(); rename(); } });
        b.addEventListener('keydown', function (ev) { if (ev.key === 'F2') { ev.preventDefault(); rename(); } });
        li.appendChild(b);
        return li;
      }
      function groupFor(gid, members) {
        var li = el('li', 'dm-selpane__group'), row = el('div', 'dm-selpane__item dm-selpane__item--group'), open = !collapsed[gid];
        row.tabIndex = 0;
        row.setAttribute('role', 'button');
        row.setAttribute('data-selection-id', 'group:' + gid);
        row.setAttribute('data-group-id', gid);
        row.setAttribute('aria-pressed', String(gsel === gid));
        row.setAttribute('aria-expanded', String(open));
        var caret = el('button', 'dm-selpane__caret', open ? '⌄' : '›');
        caret.type = 'button'; caret.tabIndex = -1;
        caret.title = open ? 'Réduire le groupe' : 'Déplier le groupe'; caret.setAttribute('aria-label', caret.title);
        caret.addEventListener('click', function (ev) { ev.stopPropagation(); collapsed[gid] = open; refresh(); });
        row.appendChild(caret);
        row.appendChild(el('span', 'dm-selpane__group-icon'));
        var name = el('span', 'dm-selpane__name', api.groupLabel(gid));
        name.title = 'Double-clic : renommer le groupe';
        row.appendChild(name);
        row.appendChild(el('span', 'dm-selpane__meta', members.length + ' objets'));
        row.title = api.groupLabel(gid) + ' — groupe de ' + members.length + ' objets. Double-clic sur le nom : renommer.';
        function pick(ev) { if (ev.ctrlKey || ev.metaKey) api.toggle(members[0].elementId); else api.select(members.map(function (m) { return m.elementId; })); }
        row.addEventListener('click', function (ev) { if (ev.target.tagName !== 'INPUT') pick(ev); });
        row.addEventListener('keydown', function (ev) { if ((ev.key === 'Enter' || ev.key === ' ') && ev.target === row) { ev.preventDefault(); pick(ev); } });
        name.addEventListener('dblclick', function (ev) {
          ev.stopPropagation();
          var field = el('input', 'dm-selpane__rename');
          field.type = 'text'; field.value = api.groupLabel(gid); field.maxLength = 120; field.setAttribute('aria-label', 'Nom du groupe');
          name.replaceWith(field); field.focus(); field.select();
          var done = false;
          // nom inchangé, vide ou refusé : la liste est quand même reconstruite (le champ ne reste jamais affiché)
          function finish(save) { if (done) return; done = true; if (save) api.renameGroup(gid, field.value); lastSig = null; refresh(); }
          field.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); finish(true); } else if (e.key === 'Escape') { e.preventDefault(); finish(false); } });
          field.addEventListener('blur', function () { finish(true); });
          field.addEventListener('click', function (e) { e.stopPropagation(); });
        });
        li.appendChild(row);
        if (open) {
          var sub = el('ol', 'dm-selpane__children');
          members.forEach(function (m) { sub.appendChild(itemFor(m, true)); });
          li.appendChild(sub);
        }
        return li;
      }
      var top = elements.slice().reverse();   // premier plan en haut ; membres d'un groupe : ordre interne conservé
      for (var i = 0; i < top.length; i++) {
        var e = top[i];
        if (!e.groupId) { list.appendChild(itemFor(e, false)); continue; }
        var members = [];
        while (i < top.length && top[i].groupId === e.groupId) members.push(top[i++]);
        i--;
        list.appendChild(groupFor(e.groupId, members));
      }
      if (focused) { var same = items().filter(function (b) { return b.getAttribute('data-selection-id') === focused; })[0]; if (same) same.focus(); }
    }
    function open() {
      if (!pane) {
        build();
        (typeof api.paneHost === 'function' ? api.paneHost() : root).appendChild(pane);
      }
      refresh();
      var current = pane.querySelector('[aria-current="true"]') || items()[0];
      if (current) current.focus();
    }
    function destroy() { if (pane) pane.remove(); pane = null; list = null; count = null; }
    return { open: open, refresh: refresh, destroy: destroy, isOpen: function () { return !!pane; } };
  }
  var map = DM.workspace.ribbonCommandMap = DM.workspace.ribbonCommandMap || {};
  map['select.all'] = { label: 'Sélectionner tout', icon: 'command', run: function (api) { api.select(api.slide().elements.map(function (e) { return e.elementId; })); } };
  map['select.pane'] = { label: 'Volet de sélection', text: 'Sélection', icon: 'customize', togglable: true,
    state: function (api) { var on = typeof api.selectionPaneOpen === 'function' && api.selectionPaneOpen(); return { disabled: false, pressed: on, reason: on ? 'Fermer le volet de sélection' : 'Liste des objets de la slide (objets superposés)' }; },
    run: function (api) { api.selectionPane(); } };
  DM.workspace.selectionPane = Object.freeze({ mount: mount });
})(window.DeckMaker = window.DeckMaker || {});
