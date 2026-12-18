/* P10-15 : onglet « Graphiques » de l'éditeur de thèmes (POC « 15 - Trame POC MENU THEME »).
   Création / modification d'un thème graphique sur un graphique FICTIF dessiné par le VRAI moteur (DM.workspace.charts.render) : aucun objet réel,
   aucune donnée, aucune liaison n'est lue ni modifiée. Quatre états distincts : thème enregistré (catalogue), thème en cours d'édition (`theme`),
   graphique fictif (reconstruit à chaque rendu, jamais enregistré), sélection / type de prévisualisation (interface seulement, jamais enregistrés).
   Le thème est un fragment de `style` au vocabulaire du moteur (palette, lineWidthPt, showMarkers, markerSizePt, background, backgroundOpacity,
   frameBorder, plotArea, titleStyle, legendStyle, showGridlines) ; les clés historiques non exposées sont conservées à l'identique.
   Interfaces pour P10-16 (gestion) et P10-21 (application) : DM.workspace.themeCharts = { defaults, previewElement, toRecord, isChartTheme }. */
(function (DM) {
  'use strict';
  var FONTS = ['Calibri', 'Arial', 'Segoe UI', 'Georgia', 'Times New Roman', 'Verdana', 'Consolas'];
  var DEFAULT_PALETTE = ['#24344B', '#317CDA', '#1AA789'];
  var TYPES = [['column', 'Colonnes'], ['line', 'Courbes'], ['area', 'Aires'], ['pie', 'Secteurs'], ['combo', 'Combiné'], ['scatter', 'Nuage']];
  var HEX = /^#[0-9A-F]{6}$/;
  var CATS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin'], BASE = [45, 63, 58, 84, 78, 95];
  var DASHES = [['solid', 'Continu'], ['dashed', 'Tirets'], ['dotted', 'Pointillés']];

  function node(tag, text, cls) { var n = document.createElement(tag); if (text) n.textContent = text; if (cls) n.className = cls; return n; }
  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function num(v) { return typeof v === 'number' && isFinite(v); }

  /** Palette EFFECTIVE (source de vérité unique de l'aperçu) : celle du thème, sinon la palette d'essai — jamais écrite dans le thème. 1 à 12 couleurs. */
  function effectivePalette(st) { return st && Array.isArray(st.palette) && st.palette.length ? st.palette : DEFAULT_PALETTE; }
  function defaults() { return { palette: DEFAULT_PALETTE.slice(), lineWidthPt: 3, markerSizePt: 4 }; }
  /** Élément FICTIF (jamais enregistré) : données synthétiques, style du thème en cours. n séries (palette), type d'essai. */
  /** P10-16 « Visualiser » : noms fictifs réalistes (aperçu seulement : jamais enregistrés, jamais lus depuis le projet). */
  var DEMO = ['MSCI World', 'Stoxx 600', 'Nasdaq 100', 'TOPIX', 'S&P 500', 'CAC 40', 'DAX', 'FTSE 100', 'Nikkei 225', 'MSCI EM', 'Euro Stoxx 50', 'SMI'];
  function previewElement(type, st, demo) {
    var palette = effectivePalette(st);
    var n = palette.length, size = DM.workspace.render.slideSize();
    var style = { title: demo ? 'Performance des indices (données fictives)' : 'Évolution des performances', showTitle: true, showLegend: true, legendPosition: 'bottom', showGridlines: st.showGridlines !== false,
      axisX: { show: true, title: null, format: { kind: 'text', decimals: 0, currency: null } }, axisY: { show: true, title: null, format: { kind: 'number', decimals: 0, currency: null } } };
    ['titleStyle', 'legendStyle', 'background', 'backgroundOpacity', 'frameBorder', 'plotArea', 'fontFamily', 'fontSizePt', 'gridlines', 'gapWidthPct'].forEach(function (k) { if (st[k] !== undefined) style[k] = clone(st[k]); });
    ['axisX', 'axisY'].forEach(function (k) { if (st[k] && st[k].labelStyle) style[k].labelStyle = clone(st[k].labelStyle); });   // apparence des libellés seulement (jamais bornes ni formats)
    var el = { elementId: 'theme-apercu', kind: 'chart', name: 'Aperçu', bindings: [], layout: { x: 0, y: 0, width: 640 / size.widthPt, height: 300 / size.heightPt, rotation: 0 }, style: style };
    var color = function (i) { return palette[i % palette.length]; };
    if (type === 'pie') {
      el.content = { chartType: 'pie', xKind: 'category', series: [], slices: [] };
      style.sliceStyles = {}; style.pie = { holeRatio: 0 };
      for (var p = 0; p < n; p++) { var key = 'p' + (p + 1); el.content.slices.push({ sliceKey: key, label: demo ? DEMO[p % DEMO.length] : 'Part ' + (p + 1), value: Math.max(6, Math.round(BASE[p % 6] * (1 - 0.06 * p)) + 5), bindingId: null }); style.sliceStyles[key] = { color: color(p) }; }
      return el;
    }
    el.content = { chartType: type === 'combo' ? 'column' : type, xKind: type === 'scatter' ? 'number' : 'category', series: [] };
    style.seriesStyles = {};
    if (type === 'scatter') style.axisX.format = { kind: 'number', decimals: 0, currency: null };
    for (var i = 0; i < n; i++) {
      var k = 's' + (i + 1), pts = BASE.map(function (v, j) { var y = Math.max(4, Math.round(10 + ((BASE[(j + 2 * i) % 6] * (1 - 0.04 * i) + 9 * i * (j + 1)) % 85))); return type === 'scatter' ? { x: (j + 1) * 10 + i * 3, y: y } : { x: CATS[j], y: y }; });
      el.content.series.push({ seriesKey: k, label: demo ? DEMO[i % DEMO.length] : 'Série ' + (i + 1), bindingId: null, cachedPoints: pts });
      var ss = { color: color(i) };
      if (type === 'line' || type === 'area' || type === 'scatter' || (type === 'combo' && i > 0)) ss.lineWidthPt = num(st.lineWidthPt) ? st.lineWidthPt : 3;
      if (type === 'line' || (type === 'combo' && i > 0)) { ss.showMarkers = st.showMarkers !== false; if (ss.showMarkers && num(st.markerSizePt)) ss.markerSizePt = st.markerSizePt; }   // taille indépendante de l'épaisseur si renseignée
      if (type === 'scatter') { ss.showMarkers = true; ss.markerSizePt = num(st.markerSizePt) ? st.markerSizePt : 4; ss.showLine = false; }
      if (type === 'combo' && i > 0) ss.chartType = 'line';
      style.seriesStyles[k] = ss;
    }
    return el;
  }
  function isChartTheme(t) { return !!t && typeof t === 'object' && typeof t.id === 'string' && typeof t.name === 'string' && t.style && typeof t.style === 'object'; }

  /** ctx : { P (palette de couleurs), overlay, catalog() -> catalogue courant, save(chartThemes) -> Promise, status(texte), close() } */
  DM.workspace.themeChartsTab = function (ctx) {
    var demo = !!ctx.demo, ref = '', P = ctx.P, theme = { id: '', name: '', style: defaults() }, type = 'column', sel = { part: 'series', index: 0 }, syncers = [], busy = false;
    var host = node('div', null, 'dm-theme-charts');
    // --- en-tête : nom, modèle enregistré, réinitialisation
    var top = node('div', null, 'dm-theme-charts__top');
    var list = node('select', null, 'dm-ui-input'); list.setAttribute('aria-label', 'Thème graphique enregistré');
    var name = node('input', null, 'dm-ui-input'); name.maxLength = 80; name.placeholder = 'Ex. Reporting Acme AM'; name.setAttribute('aria-label', 'Nom du thème graphique');
    var reset = node('button', 'Réinitialiser', 'dm-ui-btn'); reset.type = 'button';
    if (ctx.panel) list.style.display = 'none';   // P10-16 « Mes thèmes » : sélection par le panneau latéral (même gestionnaire protégé)
    [list, name, reset].forEach(function (n) { top.appendChild(n); });
    host.appendChild(top);
    // --- aperçu interactif
    var pv = node('div', null, 'dm-theme-charts__preview');
    var bar = node('div', null, 'dm-theme-charts__bar'), typeTabs = node('div', null, 'dm-theme-charts__types'), badge = node('span', null, 'dm-theme-charts__badge');
    typeTabs.setAttribute('role', 'group'); typeTabs.setAttribute('aria-label', 'Type de graphique d’essai');
    TYPES.forEach(function (t) { var b = node('button', t[1], 'dm-theme-charts__type'); b.type = 'button'; b.setAttribute('data-type', t[0]); b.onclick = function () { type = t[0]; ensureSel(); render(); renderSettings(); renderChips(); }; typeTabs.appendChild(b); });
    bar.appendChild(typeTabs); bar.appendChild(badge); pv.appendChild(bar);
    var stage = node('div', null, 'dm-theme-charts__stage'); pv.appendChild(stage);
    var chips = node('div', null, 'dm-theme-charts__chips'); chips.setAttribute('role', 'group'); chips.setAttribute('aria-label', 'Composants du graphique'); pv.appendChild(chips);
    host.appendChild(pv);
    // --- trois cartes : élément sélectionné, palette, composants
    var cards = node('div', null, 'dm-theme-charts__cards'), cardSel = node('section', null, 'dm-theme-charts__card'), cardPal = node('section', null, 'dm-theme-charts__card'), cardAcc = node('section', null, 'dm-theme-charts__card');
    [cardSel, cardPal, cardAcc].forEach(function (c) { cards.appendChild(c); }); host.appendChild(cards);
    var status = node('p'); status.setAttribute('role', 'status'); host.appendChild(status);
    var foot = node('div', null, 'dm-workspace-dialog__foot dm-theme-charts__foot'); host.appendChild(foot);
    function button(label, cls, fn) { var b = node('button', label, 'dm-ui-btn' + (cls ? ' ' + cls : '')); b.type = 'button'; b.onclick = fn; foot.appendChild(b); return b; }
    var del = button('Supprimer le modèle', '', function () {   // P10-16 : opération destructrice confirmée, secondaire
      if (busy || !theme.id) return;
      var cible = (chartThemes().filter(function (t) { return t.id === theme.id; })[0] || theme).name;
      (ctx.decide ? ctx.decide({ title: 'Supprimer ce thème ?', text: 'Le thème graphique « ' + cible + ' » sera supprimé du catalogue partagé. Les graphiques déjà mis en forme conservent leurs styles.',
        actions: [['cancel', 'Annuler'], ['delete', 'Supprimer le thème', 'dm-ui-btn--danger']] }) : Promise.resolve('delete')).then(function (v) { if (v === 'delete') persist(true); });
    });
    var save = button('Sauvegarder le thème', 'dm-ui-btn--primary', function () { persist(false); });
    button('Fermer', '', function () { ctx.close(); });
    // --- composants disponibles selon le type (axes et quadrillage : absents des secteurs ; propriétés conservées en mémoire dans `theme`)
    function parts() {
      var n = effPal().length, out = [];
      for (var i = 0; i < n; i++) out.push({ part: 'series', index: i, label: (type === 'pie' ? 'Part ' : 'Série ') + (i + 1) });
      out.push({ part: 'chartArea', label: 'Fond global' }, { part: 'plotArea', label: 'Zone de tracé' }, { part: 'title', label: 'Titre' }, { part: 'legend', label: 'Légende' });
      if (type !== 'pie') out.push({ part: 'axes', label: 'Axes' }, { part: 'grid', label: 'Quadrillage' });
      return out;
    }
    function effPal() { return effectivePalette(theme.style); }
    function same(a, b) { return a.part === b.part && (a.part !== 'series' || a.index === b.index); }
    function ensureSel() { if (!parts().some(function (p) { return same(p, sel); })) sel = { part: 'series', index: 0 }; }
    function labelOf(s) { var f = parts().filter(function (p) { return same(p, s); })[0]; return f ? f.label : ''; }
    // --- rendu : moteur réel, puis marquage de la sélection (classe d'interface, jamais enregistrée)
    function render() {
      var tmp = document.createElement('div');
      DM.workspace.charts.render(tmp, previewElement(type, theme.style, demo));
      var svg = tmp.firstChild;
      stage.textContent = '';
      var fb = theme.style.frameBorder;   // contour du graphique : porté par le cadre de l'objet dans le Workspace, simulé ici autour de l'aperçu (jamais enregistré en tant que tel)
      stage.style.border = fb && fb.enabled !== false && fb.color && num(fb.widthPt) ? (fb.widthPt * 4 / 3) + 'px ' + (fb.dash === 'dashed' ? 'dashed' : fb.dash === 'dotted' ? 'dotted' : 'solid') + ' ' + fb.color : '';
      if (!svg) return;
      stage.appendChild(svg);
      mark(svg);
      svg.onclick = function (ev) {
        var t = ev.target, p = t.closest ? t.closest('[data-chart-part]') : null, pick = null;
        if (p) {
          var kind = p.getAttribute('data-chart-part'), key = p.getAttribute('data-chart-key');
          pick = kind === 'series' || kind === 'slice' ? { part: 'series', index: Math.max(0, parseInt(String(key).slice(1), 10) - 1) } : kind === 'plotArea' || kind === 'title' || kind === 'legend' ? { part: kind } : kind === 'axisX' || kind === 'axisY' ? { part: 'axes' } : null;   // P10-17 : graduations désormais marquées (axisX / axisY) = « Axes » comme avant
        } else if (t.closest && t.closest('.dm-workspace-chart__grid')) pick = { part: 'grid' };
        else if (t.closest && t.closest('.dm-workspace-chart__label')) pick = { part: 'axes' };
        else pick = { part: 'chartArea' };
        if (pick && (pick.part === 'plotArea' || pick.part === 'chartArea')) {   // une ligne de quadrillage fine : sélectionnée si le clic tombe à moins de 5 px d'elle
          var gl = svg.querySelectorAll('.dm-workspace-chart__grid');
          for (var g = 0; g < gl.length; g++) { var r = gl[g].getBoundingClientRect(); if (ev.clientX >= r.left - 5 && ev.clientX <= r.right + 5 && ev.clientY >= r.top - 5 && ev.clientY <= r.bottom + 5) { pick = { part: 'grid' }; break; } }
        }
        if (pick && parts().some(function (q) { return same(q, pick); })) select(pick);
      };
    }
    function mark(svg) {
      var q = function (s) { return svg.querySelectorAll(s); }, add = function (list) { for (var i = 0; i < list.length; i++) list[i].classList.add('dm-theme-sel'); };
      if (sel.part === 'series') add(q('[data-chart-part="' + (type === 'pie' ? 'slice' : 'series') + '"][data-chart-key="' + (type === 'pie' ? 'p' : 's') + (sel.index + 1) + '"]'));
      else if (sel.part === 'chartArea') svg.classList.add('dm-theme-sel-area');
      else if (sel.part === 'plotArea' || sel.part === 'title' || sel.part === 'legend') add(q('[data-chart-part="' + sel.part + '"]'));
      else if (sel.part === 'grid') add(q('.dm-workspace-chart__grid'));
      else if (sel.part === 'axes') add(q('.dm-workspace-chart__label'));
    }
    function select(s) { sel = s; render(); renderSettings(); renderChips(); }
    function renderChips() {
      chips.textContent = '';
      parts().forEach(function (p) { var b = node('button', p.label, 'dm-theme-charts__chip' + (same(p, sel) ? ' is-selected' : '')); b.type = 'button'; b.setAttribute('aria-pressed', String(same(p, sel))); b.onclick = function () { select(p.part === 'series' ? { part: 'series', index: p.index } : { part: p.part }); }; chips.appendChild(b); });
      Array.prototype.forEach.call(typeTabs.children, function (b) { var on = b.getAttribute('data-type') === type; b.classList.toggle('is-selected', on); b.setAttribute('aria-pressed', String(on)); });
      badge.textContent = labelOf(sel);
    }
    // --- constructeurs de contrôles (source de vérité unique : theme.style)
    function field(label, input, parent) { var l = node('label', label, 'dm-theme-charts__field'); input.setAttribute('aria-label', label); l.appendChild(input); parent.appendChild(l); return input; }
    function changed() { render(); syncers.forEach(function (s) { s(); }); }
    function setStyle(k, v) { if (busy) return; if (v === undefined || v === null) delete theme.style[k]; else theme.style[k] = v; changed(); }
    function sub(k) { var o = theme.style[k]; return o && typeof o === 'object' ? o : {}; }
    function setSub(k, prop, v) { if (busy) return; var o = clone(sub(k)); if (v === undefined || v === null) delete o[prop]; else o[prop] = v; if (Object.keys(o).length) theme.style[k] = o; else delete theme.style[k]; changed(); }
    function getDeep(path) { var o = theme.style; for (var i = 0; i < path.length; i++) { if (!o || typeof o !== 'object') return undefined; o = o[path[i]]; } return o; }
    /** Écrit (ou retire si null) une propriété imbriquée et élague les objets devenus vides : seule la propriété éditée est matérialisée. */
    function setDeep(path, v) {
      if (busy) return;
      var root = clone(theme.style), o = root, chain = [];
      for (var i = 0; i < path.length - 1; i++) { if (!o[path[i]] || typeof o[path[i]] !== 'object') o[path[i]] = {}; chain.push([o, path[i]]); o = o[path[i]]; }
      if (v === undefined || v === null) delete o[path[path.length - 1]]; else o[path[path.length - 1]] = v;
      for (var j = chain.length - 1; j >= 0; j--) { if (!Object.keys(chain[j][0][chain[j][1]]).length) delete chain[j][0][chain[j][1]]; }
      theme.style = root; changed();
    }
    function colorWidget(label, get, set, parent) {
      var row = node('div', null, 'dm-theme-charts__color'), sw = node('button', null, 'dm-theme-charts__swatch'), hex = node('input', null, 'dm-ui-input');
      sw.type = 'button'; sw.setAttribute('aria-label', 'Palette : ' + label); hex.maxLength = 7; hex.setAttribute('aria-label', label); hex.placeholder = 'Aucune';
      var l = node('label', label, 'dm-theme-charts__field'); row.appendChild(sw); row.appendChild(hex); l.appendChild(row); parent.appendChild(l);
      sw.onclick = function () { var pk = P.open({ anchor: sw, container: ctx.overlay, family: 'fill', title: label, current: get() || '#FFFFFF', onPick: function (h) { set(P.normalize(h)); } }); pk.node.style.zIndex = 'calc(var(--dm-z-modal) + 1)'; };
      hex.onchange = function () { var v = String(hex.value).trim(); if (v === '') { set(null); return; } var h = P.normalize(v); if (!h) { status.textContent = 'Couleur invalide : utilisez #RRGGBB.'; hex.value = get() || ''; return; } status.textContent = ''; set(h); };
      var sync = function () { var c = get(); sw.style.background = c || 'transparent'; if (document.activeElement !== hex) hex.value = c || ''; }; syncers.push(sync); sync();
      return row;
    }
    function numberWidget(label, get, set, min, max, step, parent, unit) {
      var inp = node('input', null, 'dm-ui-input'); inp.type = 'number'; inp.min = min; inp.max = max; inp.step = step;
      field(label, inp, parent);
      inp.onchange = function () { var v = Number(String(inp.value).replace(',', '.')); if (String(inp.value).trim() === '' || !isFinite(v) || v < min || v > max) { status.textContent = label + ' : de ' + min + ' à ' + max + (unit || '') + '.'; inp.value = get() === undefined ? '' : get(); return; } status.textContent = ''; set(v); };
      var sync = function () { if (document.activeElement !== inp) inp.value = get() === undefined ? '' : get(); }; syncers.push(sync); sync();
      return inp;
    }
    function toggleWidget(label, get, set, parent) {
      var c = node('label', null, 'dm-theme-charts__check'), i = node('input'); i.type = 'checkbox'; i.setAttribute('aria-label', label); c.appendChild(i); c.appendChild(node('span', label)); parent.appendChild(c);
      i.onchange = function () { set(i.checked); }; var sync = function () { i.checked = !!get(); }; syncers.push(sync); sync();
    }
    function selectWidget(label, options, get, set, parent) {
      var s = node('select', null, 'dm-ui-input'); options.forEach(function (o) { var x = node('option', o[1]); x.value = o[0]; s.appendChild(x); }); field(label, s, parent);
      s.onchange = function () { set(s.value); }; var sync = function () { var v = get(); if (v && !options.some(function (o) { return o[0] === v; })) { var x = node('option', v); x.value = v; s.appendChild(x); } s.value = v || options[0][0]; }; syncers.push(sync); sync();
    }
    function textStyleCard(prop, parent, boldDefault) {
      selectWidget('Police', FONTS.map(function (f) { return [f, f]; }), function () { return sub(prop).fontFamily || FONTS[0]; }, function (v) { setSub(prop, 'fontFamily', v); }, parent);
      numberWidget('Taille (pt)', function () { return sub(prop).fontSizePt; }, function (v) { setSub(prop, 'fontSizePt', v); }, 1, 4000, 0.5, parent, ' pt');
      colorWidget('Couleur du texte', function () { return sub(prop).color || null; }, function (v) { setSub(prop, 'color', v); }, parent);
      toggleWidget('Gras', function () { return sub(prop).bold === undefined ? boldDefault : sub(prop).bold; }, function (v) { setSub(prop, 'bold', v); }, parent);
    }
    function borderCard(prop, parent) {
      var fb = function () { return (prop === 'frameBorder' ? theme.style.frameBorder : sub('plotArea').frameBorder) || {}; };
      var write = function (patch) {
        var cur = clone(fb()), next = Object.assign({ enabled: true, sides: { top: true, right: true, bottom: true, left: true }, widthPt: 1, dash: 'solid', color: '#1D2939' }, cur, patch);
        if (!next.color || !(num(next.widthPt) && next.widthPt > 0)) next.enabled = false;
        if (prop === 'frameBorder') setStyle('frameBorder', next); else setSub('plotArea', 'frameBorder', next);
      };
      colorWidget('Couleur du contour', function () { return fb().enabled === false ? null : fb().color || null; }, function (v) { if (v === null) write({ enabled: false }); else write({ color: v, enabled: true }); }, parent);
      numberWidget('Épaisseur du contour (pt)', function () { return fb().widthPt; }, function (v) { write({ widthPt: v, enabled: true }); }, 0.25, 12, 0.25, parent, ' pt');
      selectWidget('Style du contour', DASHES, function () { return fb().dash || 'solid'; }, function (v) { write({ dash: v, enabled: true }); }, parent);
    }
    function fillCard(prop, parent) {   // fond + opacité ; chartArea = background / backgroundOpacity ; plotArea = plotArea.background / plotArea.opacity
      var area = prop === 'chartArea';
      colorWidget('Couleur de fond', function () { return area ? theme.style.background || null : sub('plotArea').background || null; },
        function (v) { if (area) setStyle('background', v); else setSub('plotArea', 'background', v); }, parent);
      numberWidget('Opacité (%)', function () { var o = area ? theme.style.backgroundOpacity : sub('plotArea').opacity; return o === undefined ? 100 : Math.round(o * 100); },
        function (v) { var o = v >= 100 ? null : v / 100; if (area) setStyle('backgroundOpacity', o); else setSub('plotArea', 'opacity', o); }, 0, 100, 5, parent, ' %');
    }
    function gridCard(role, title, parent) {   // apparence du quadrillage d'un rôle d'axe (style.gridlines.<rôle>) ; l'affichage des valeurs reste style.showGridlines
      parent.appendChild(node('h4', title, 'dm-theme-charts__sub'));
      var P1 = ['gridlines', role];
      var edit = function (prop, v) { setDeep(P1.concat(prop), v); if (role === 'category' && v !== null && getDeep(P1.concat('show')) === undefined) setDeep(P1.concat('show'), true); };   // régler l'apparence des lignes verticales les affiche
      if (role === 'value') toggleWidget('Afficher — ' + title, function () { return theme.style.showGridlines !== false; }, function (v) { setStyle('showGridlines', v ? null : false); }, parent);
      else toggleWidget('Afficher — ' + title, function () { return getDeep(P1.concat('show')) === true; }, function (v) { setDeep(P1.concat('show'), v ? true : null); }, parent);
      colorWidget('Couleur — ' + title, function () { return getDeep(P1.concat('color')) || null; }, function (v) { edit('color', v); }, parent);
      numberWidget('Épaisseur (pt) — ' + title, function () { var w = getDeep(P1.concat('widthPt')); return w === undefined ? 0.75 : w; }, function (v) { edit('widthPt', v); }, 0.25, 6, 0.25, parent, ' pt');
      selectWidget('Style — ' + title, [['solid', 'Continu'], ['dash', 'Tirets'], ['dot', 'Pointillés']], function () { return getDeep(P1.concat('dash')) || 'solid'; }, function (v) { edit('dash', v); }, parent);
      selectWidget('Intensité — ' + title, [['full', 'Pleine'], ['medium', 'Moyenne'], ['light', 'Légère']], function () { return getDeep(P1.concat('intensity')) || 'full'; }, function (v) { edit('intensity', v); }, parent);
    }
    function axisCard(key, title, parent) {   // style.<axe>.labelStyle : police, taille, couleur, gras des libellés
      parent.appendChild(node('h4', title, 'dm-theme-charts__sub'));
      var P1 = [key, 'labelStyle'];
      selectWidget('Police — ' + title, FONTS.map(function (f) { return [f, f]; }), function () { return getDeep(P1.concat('fontFamily')) || FONTS[0]; }, function (v) { setDeep(P1.concat('fontFamily'), v); }, parent);
      numberWidget('Taille (pt) — ' + title, function () { return getDeep(P1.concat('fontSizePt')); }, function (v) { setDeep(P1.concat('fontSizePt'), v); }, 1, 4000, 0.5, parent, ' pt');
      colorWidget('Couleur du texte — ' + title, function () { return getDeep(P1.concat('color')) || null; }, function (v) { setDeep(P1.concat('color'), v); }, parent);
      toggleWidget('Gras — ' + title, function () { return getDeep(P1.concat('bold')) === true; }, function (v) { setDeep(P1.concat('bold'), v ? true : null); }, parent);
    }
    function note(text, parent) { parent.appendChild(node('p', text, 'dm-theme-charts__note')); }
    function setPalette(i, hex) { if (busy) return; var pal = effPal().slice(); if (!(i >= 0 && i < pal.length) || !hex) return; pal[i] = hex; theme.style.palette = pal; changed(); }   // action explicite : seule la palette complète et dense est matérialisée
    function addColor() { if (busy) return; var pal = effPal().slice(); if (pal.length >= 12) return; pal.push(DEFAULT_PALETTE[pal.length % 3]); theme.style.palette = pal; sel = { part: 'series', index: pal.length - 1 }; full(); }
    function removeColor(i) { if (busy) return; var pal = effPal().slice(); if (pal.length <= 1 || !(i >= 0 && i < pal.length)) return; pal.splice(i, 1); theme.style.palette = pal; ensureSel(); full(); }
    function renderSettings() {
      syncers = []; cardSel.textContent = ''; cardPal.textContent = ''; cardAcc.textContent = '';
      var head = node('div', null, 'dm-theme-charts__cardhead'); head.appendChild(node('h3', labelOf(sel) || 'Élément')); head.appendChild(node('span', 'Élément sélectionné')); cardSel.appendChild(head);
      var body = node('div', null, 'dm-theme-charts__cardbody'); cardSel.appendChild(body);
      if (sel.part === 'series') {
        var i = sel.index;
        colorWidget('Couleur de la série ' + (i + 1), function () { return effPal()[i] || null; }, function (v) { if (v) setPalette(i, v); }, body);
        var drawsLine = type === 'line' || type === 'area' || (type === 'combo' && i > 0);   // D4 : jamais de réglage sans effet (nuage sans ligne, colonnes, secteurs)
        if (drawsLine) {
          numberWidget('Épaisseur du trait (pt) — toutes les séries', function () { return theme.style.lineWidthPt === undefined ? 3 : theme.style.lineWidthPt; }, function (v) { setStyle('lineWidthPt', v); }, 0.5, 12, 0.5, body, ' pt');
        }
        if (type === 'column' || (type === 'combo' && i === 0)) {   // espacement : seulement si la série sélectionnée est une colonne (global : toutes les colonnes du graphique)
          numberWidget('Espacement des colonnes (%) — toutes les colonnes', function () { return theme.style.gapWidthPct; }, function (v) { setStyle('gapWidthPct', v); }, 0, 500, 10, body, ' %');
          var auto = node('button', 'Espacement automatique', 'dm-ui-btn dm-theme-charts__auto'); auto.type = 'button'; auto.onclick = function () { setStyle('gapWidthPct', null); }; body.appendChild(auto);
        }
        if ((type === 'line' || (type === 'combo' && i > 0)) && theme.style.showMarkers !== false) {   // taille indépendante : sans effet si les marqueurs sont masqués
          numberWidget('Taille des marqueurs (pt) — toutes les séries', function () { return theme.style.markerSizePt; }, function (v) { setStyle('markerSizePt', v); }, 1, 20, 0.5, body, ' pt');
        }
        if (type === 'line' || (type === 'combo' && i > 0)) toggleWidget('Marqueurs — toutes les séries', function () { return theme.style.showMarkers !== false; }, function (v) { setStyle('showMarkers', v ? null : false); renderSettings(); }, body);   // la taille n'est proposée que si les marqueurs sont affichés
        if (type === 'scatter') numberWidget('Taille des marqueurs (pt) — toutes les séries', function () { return theme.style.markerSizePt === undefined ? 4 : theme.style.markerSizePt; }, function (v) { setStyle('markerSizePt', v); }, 1, 20, 0.5, body, ' pt');
      } else if (sel.part === 'title') textStyleCard('titleStyle', body, true);
      else if (sel.part === 'legend') textStyleCard('legendStyle', body, false);
      else if (sel.part === 'chartArea') { fillCard('chartArea', body); borderCard('frameBorder', body); }
      else if (sel.part === 'plotArea') { fillCard('plotArea', body); borderCard('plotArea', body); }
      else if (sel.part === 'grid') {
        gridCard('value', 'Quadrillage — axe des valeurs (horizontal)', body);
        gridCard('category', 'Quadrillage — axe des catégories (vertical)', body);
        note('Le thème suit le rôle de l’axe : sur des barres horizontales, les directions sont inversées. Fréquence et lignes intermédiaires ne font pas partie d’un thème.', body);
      } else if (sel.part === 'axes') {
        axisCard('axisX', 'Axe X (catégories / abscisses)', body);
        axisCard('axisY', 'Axe Y (valeurs)', body);
        note('Apparence des libellés seulement : limites, dates, graduations, formats et devises ne font jamais partie d’un thème.', body);
      }
      // palette du thème (mêmes valeurs que la série sélectionnée)
      var h2 = node('div', null, 'dm-theme-charts__cardhead'); h2.appendChild(node('h3', 'Palette du thème')); h2.appendChild(node('span', 'Couleurs des séries')); cardPal.appendChild(h2);
      var pb = node('div', null, 'dm-theme-charts__cardbody'); cardPal.appendChild(pb);
      effPal().forEach(function (c, idx) {
        colorWidget((type === 'pie' ? 'Part ' : 'Série ') + (idx + 1), function () { return effPal()[idx] || null; }, function (v) { if (v) setPalette(idx, v); }, pb);
        var rm = node('button', '×', 'dm-ui-btn dm-theme-charts__remove'); rm.type = 'button'; rm.setAttribute('aria-label', 'Supprimer la couleur ' + (idx + 1)); rm.title = 'Supprimer cette couleur'; rm.disabled = effPal().length <= 1;
        rm.onclick = function () { removeColor(idx); }; pb.lastChild.querySelector('.dm-theme-charts__color').appendChild(rm);
      });
      var add = node('button', '+ Couleur', 'dm-ui-btn'); add.type = 'button'; add.disabled = effPal().length >= 12;
      add.onclick = addColor; pb.appendChild(add);
      var h3 = node('div', null, 'dm-theme-charts__cardhead'); h3.appendChild(node('h3', 'Composants du graphique')); h3.appendChild(node('span', 'Accès rapide')); cardAcc.appendChild(h3);
      var ab = node('div', null, 'dm-theme-charts__cardbody dm-theme-charts__accbody'); cardAcc.appendChild(ab);
      ['chartArea', 'plotArea', 'title', 'legend', 'axes', 'grid'].forEach(function (k) { var p = parts().filter(function (q) { return q.part === k; })[0]; if (!p) return; var b = node('button', p.label, 'dm-theme-charts__chip' + (same(p, sel) ? ' is-selected' : '')); b.type = 'button'; b.onclick = function () { select({ part: k }); }; ab.appendChild(b); });
      ab.appendChild(node('p', 'Titres et légendes conservent leurs textes réels : le thème ne change que leur apparence.', 'dm-theme-charts__note'));
    }
    // --- enregistrement (catalogue partagé existant) ---------------------------------------------------------------------------------------
    function record() {
      var raw = name.value, unchanged = !!theme.id && raw === theme.name;   // D7 : un nom historique non modifié reste strictement identique (ni trim ni validation de nouveau nom)
      var n = unchanged ? theme.name : raw.trim();
      if (!unchanged && !(P.nameOk ? P.nameOk(n) : n)) { status.textContent = 'Nom attendu : 1 à 80 caractères.'; name.focus(); return null; }
      if (!unchanged && chartThemes().some(function (t) { return t.id !== theme.id && t.name === n; })) { status.textContent = 'Un thème portant ce nom existe déjà.'; name.focus(); return null; }
      return { id: theme.id || 'gtheme-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8), name: n, style: clone(theme.style) };
    }
    function chartThemes() { var c = ctx.catalog(); return c && Array.isArray(c.chartThemes) ? c.chartThemes : []; }
    /** Verrou pendant l'enregistrement : rien de ce qui pourrait être perdu à la resynchronisation n'est modifiable (nom, palettes, composants, thème, type…). */
    function lock(b, ok) {
      busy = b;
      [top, pv, cards].forEach(function (n) { if (b) n.setAttribute('inert', ''); else n.removeAttribute('inert'); });
      if (b) { var fm = host.closest && host.closest('form'); if (fm) { fm.tabIndex = -1; fm.focus(); } }   // le focus ne reste pas dans une zone inerte : Échap / Fermer restent utilisables
      if (b && P.close) P.close(false);   // sélecteur de couleur déjà ouvert : fermé (son rappel est de toute façon sans effet : setStyle / setSub / setPalette refusent)
      if (ctx.onBusy) ctx.onBusy(b, ok);
      controls();
    }
    function snap() { return JSON.stringify({ n: name.value, s: theme.style }); }
    function marquerPropre() { ref = snap(); }   // P10-16 : référence = thème chargé / créé / enregistré (le mode Visualiser n'en fait pas partie)
    function dirty() { return snap() !== ref; }
    /** Enregistre ; promesse résolue à true seulement si le serveur a ACCEPTÉ (jamais de réussite affichée sur un échec). */
    function persist(deleting) {
      if (busy || !ctx.catalog() || (ctx.canSave && !ctx.canSave())) return Promise.resolve(false);   // un seul enregistrement à la fois, tous onglets confondus
      var rec = deleting ? null : record(); if (!deleting && !rec) return Promise.resolve(false);
      var next = [], found = false; chartThemes().forEach(function (t) { if (t.id !== theme.id) next.push(t); else if (rec) { next.push(rec); found = true; } }); if (rec && !found) next.push(rec);   // thème existant remplacé À SA PLACE (ordre du catalogue conservé)
      lock(true); status.textContent = 'Enregistrement…';
      var ok = false;
      return ctx.save(next).then(function (c) {
        var saved = rec ? (Array.isArray(c.chartThemes) ? c.chartThemes : []).filter(function (t) { return t.id === rec.id; })[0] : null;
        theme = rec ? { id: rec.id, name: (saved || rec).name, style: clone((saved || rec).style) } : { id: '', name: '', style: defaults() };   // resynchronisation sur le catalogue effectivement retourné
        name.value = theme.name; renderList(); full(); marquerPropre(); ok = true;
        status.textContent = deleting ? 'Thème supprimé du catalogue partagé.' : 'Thème enregistré dans le catalogue partagé.';
      }).catch(function (e) {   // échec : brouillon conservé, nouvelle tentative possible ; le catalogue est relu (révision à jour) sans toucher au brouillon
        status.textContent = (e && e.message ? e.message : 'Enregistrement impossible.') + ' Votre brouillon est conservé : vous pouvez réessayer.';
        if (ctx.reload) ctx.reload().catch(function () {});
      }).then(function () { lock(false, ok); return ok; });
    }
    function controls() { save.disabled = busy || !ctx.catalog(); del.disabled = busy || !theme.id; list.disabled = busy || !ctx.catalog(); name.disabled = busy; reset.disabled = busy; if (ctx.onChange) ctx.onChange(); }
    function renderList() {
      list.textContent = ''; var f = node('option', 'Nouveau thème'); f.value = ''; list.appendChild(f);
      chartThemes().forEach(function (t) { var o = node('option', t.name); o.value = t.id; list.appendChild(o); }); list.value = theme.id; controls();
    }
    function charger(id) {
      var t = chartThemes().filter(function (x) { return x.id === id; })[0];
      theme = t ? { id: t.id, name: t.name, style: clone(t.style) } : { id: '', name: '', style: defaults() };
      // thème historique sans palette : l'aperçu utilise la palette d'essai (effectivePalette) ; rien n'est écrit dans le thème
      name.value = theme.name; list.value = theme.id; status.textContent = ''; full(); controls(); marquerPropre();
    }
    list.onchange = function () {   // P10-16 : le brouillon actif n'est jamais remplacé silencieusement
      var cible = list.value;
      if (busy) { list.value = theme.id; return; }
      if (!dirty() || !ctx.decide) { charger(cible); return; }
      list.value = theme.id;
      ctx.decide({ title: 'Modifications non sauvegardées', text: 'Le thème graphique en cours a été modifié. Que voulez-vous faire avant de changer de modèle ?' }).then(function (v) {
        if (v === 'discard') charger(cible);
        else if (v === 'save') persist(false).then(function (ok) { if (ok) charger(cible); });
      });
    };
    reset.onclick = function () { if (busy) return; theme = { id: theme.id, name: name.value, style: defaults() }; status.textContent = ''; full(); };
    function full() { ensureSel(); render(); renderSettings(); renderChips(); }
    function apresDecision(suite) {   // protection V99 du brouillon avant de le remplacer
      if (!dirty() || !ctx.decide) { suite(); return; }
      ctx.decide({ title: 'Modifications non sauvegardées', text: 'Le thème graphique en cours a été modifié. Que voulez-vous faire avant de continuer ?' }).then(function (v) {
        if (v === 'discard') suite();
        else if (v === 'save') persist(false).then(function (ok) { if (ok) suite(); });
      });
    }
    function dupliquer() {
      if (busy || !theme.id) return;
      var id = theme.id;
      apresDecision(function () {
        var src = chartThemes().filter(function (t) { return t.id === id; })[0]; if (!src) return;
        theme = { id: '', name: src.name + ' \u2014 copie', style: clone(src.style) };   // nouvel identifiant attribué à la sauvegarde ; original intact
        name.value = theme.name; list.value = ''; status.textContent = ''; full(); controls(); ref = ''; name.focus(); name.select();
      });
    }
    function renommer() {
      if (busy || !theme.id) return;
      name.focus(); name.select(); status.textContent = 'Saisissez le nouveau nom, puis cliquez sur \u00ab Sauvegarder le thème \u00bb.';
    }
    full(); controls(); marquerPropre();
    if (ctx.panel) del.style.display = 'none';   // suppression depuis le panneau « Mes thèmes » (même confirmation)
    return { node: host, foot: foot, refresh: function () { var d = dirty(); renderList(); full(); if (!d) marquerPropre(); }, state: function () { return clone(theme); }, setType: function (t) { type = t; full(); },
      dirty: dirty, save: function () { return persist(false); }, busy: function () { return busy; },
      setPreview: function (b) { demo = !!b; render(); },
      themes: function () { return chartThemes(); }, currentId: function () { return theme.id; },
      pick: function (id) { if (busy) return; list.value = id; list.onchange(); }, duplicate: dupliquer, rename: renommer, remove: function () { del.onclick(); } };
  };
  DM.workspace.themeCharts = { defaults: defaults, effectivePalette: effectivePalette, previewElement: previewElement, isChartTheme: isChartTheme, types: TYPES.map(function (t) { return t[0]; }) };
})(window.DeckMaker);
