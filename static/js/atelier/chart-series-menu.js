/* P11-26 : menus « Modifier les séries » et « Réglages » (camembert, anneau, demi-anneau).
   Même mécanisme que le menu Axes : le Workspace applique les opérations existantes (ops07). */
(function (DM) {
  'use strict';
  DM.workspace = DM.workspace || {};

  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; }
  function ops() { return DM.workspace.ops07; }
  var TYPES = [['column', 'Histogramme'], ['line', 'Courbe'], ['area', 'Aire']];
  var LABELS = { line: 'Courbes', column: 'Histogramme', bar: 'Barres', area: 'Aires', scatter: 'Nuage de points', pie: 'Camembert', doughnut: 'Anneau' };

  function field(label, control) {
    var f = h('label', 'dm-axesmenu__field dm-axesmenu__field--wide');
    f.appendChild(h('span', 'dm-axesmenu__label', label));
    f.appendChild(control);
    return f;
  }
  function select(id, options, value, onChange, disabled) {
    var s = h('select', 'dm-ui-select dm-axesmenu__ctl'); s.id = id; s.disabled = !!disabled;
    options.forEach(function (o) {
      var op = h('option', null, o[1]); op.value = o[0]; if (o[2]) op.disabled = true; s.appendChild(op);
    });
    s.value = value;
    s.addEventListener('change', function () { onChange(s.value); });
    return s;
  }
  function num(id, value, min, max, step, onChange) {
    var i = h('input', 'dm-ui-input dm-axesmenu__ctl'); i.type = 'number'; i.id = id;
    i.min = String(min); i.max = String(max); i.step = String(step); i.value = String(value);
    i.addEventListener('change', function () { onChange(i.value); });
    return i;
  }
  function check(id, label, on, onChange, disabled, tip) {
    var w = h('label', 'dm-axesmenu__check'), i = h('input'); i.type = 'checkbox'; i.id = id; i.checked = !!on; i.disabled = !!disabled;
    i.addEventListener('change', function () { onChange(i.checked); });
    w.appendChild(i); w.appendChild(h('span', null, label)); if (tip) w.title = tip;
    return w;
  }

  /** Ne pas reconstruire le menu tant qu'un bouton est enfoncé : le clic (mouseup) doit atteindre le même bouton. */
  function guarded(node, refresh) {
    var down = 0, wait = false;
    node.addEventListener('pointerdown', function () { down++; });
    function up() {
      if (down) down--;
      if (down || !wait) return;
      wait = false;
      setTimeout(function () { if (node.isConnected && !down) refresh(); }, 0);
    }
    node.addEventListener('pointerup', up);
    node.addEventListener('pointercancel', up);
    return function () { if (down) { wait = true; return; } refresh(); };
  }

  function createSeries(ctx) {
    var node = h('div', 'dm-axesmenu'); node.setAttribute('role', 'group'); node.setAttribute('aria-label', 'Modifier les séries');
    function refresh() {
      var e = ctx.element(), O = ops();
      node.textContent = '';
      if (!e || e.kind !== 'chart' || O.chartTypeOf(e) === 'pie' || O.chartTypeOf(e) === 'doughnut' || O.chartTypeOf(e) === 'halfDoughnut') {
        node.appendChild(h('p', 'dm-axesmenu__hint', 'Ce graphique n\'a pas de séries modifiables ici.')); return;
      }
      var list = e.content.series || [];
      if (!list.length) { node.appendChild(h('p', 'dm-axesmenu__hint', 'Aucune série.')); return; }
      var key = ctx.seriesKey();
      if (!list.some(function (s) { return s.seriesKey === key; })) key = list[0].seriesKey;
      var s = list.filter(function (x) { return x.seriesKey === key; })[0];
      var st = (e.style.seriesStyles || {})[key] || {};
      var eff = st.chartType || e.content.chartType;
      var canMix = ['line', 'column', 'area'].indexOf(e.content.chartType) !== -1 && !e.style.stacking;
      var isXY = e.content.chartType === 'scatter';
      var onSec = st.axis === 'secondary';
      var primary = list.filter(function (x) { return ((e.style.seriesStyles || {})[x.seriesKey] || {}).axis !== 'secondary'; }).length;
      var head = h('div', 'dm-axesmenu__head');
      head.appendChild(h('strong', null, 'Modifier les séries'));
      head.appendChild(h('small', null, LABELS[eff] || eff));
      node.appendChild(head);
      var panel = h('div', 'dm-axesmenu__panel');
      panel.appendChild(h('h4', 'dm-axesmenu__coltitle', 'Série à modifier'));
      var row = h('div', 'dm-seriesmenu__pick');
      var sw = h('span', 'dm-seriesmenu__swatch'); sw.style.background = st.color || '#98A2B3'; row.appendChild(sw);
      row.appendChild(select('dm-series-pick', list.map(function (x) { return [x.seriesKey, x.label || x.seriesKey]; }), key, function (v) { ctx.setSeries(v); refresh(); }));
      panel.appendChild(row);
      if (canMix) panel.appendChild(field('Type de série', select('dm-series-type', TYPES, eff, function (v) { ctx.apply(O.setSeriesType(e, key, v)); })));
      else panel.appendChild(field('Type de série', select('dm-series-type', [[eff, LABELS[eff] || eff]], eff, function () {}, true)));
      if (e.style.stacking) panel.appendChild(h('p', 'dm-axesmenu__hint', 'Choisissez une variante non empilée pour combiner les types.'));
      if (canMix) {
        var axisOpts = [['primary', 'Principal (gauche)'], ['secondary', 'Secondaire (droite)', !onSec && primary <= 1]];
        panel.appendChild(field('Axe Y', select('dm-series-axis', axisOpts, onSec ? 'secondary' : 'primary', function (v) { ctx.apply(O.setSeriesAxis(ctx.element(), key, v)); })));
      }
      if (eff === 'line' || eff === 'area' || (isXY && st.showLine)) {
        panel.appendChild(field('Épaisseur du trait (pt)', num('dm-series-width', st.lineWidthPt || 2, 0.5, 12, 0.5, function (v) {
          var n = Number(v);
          if (!isFinite(n) || n < 0.5 || n > 12) { ctx.warn('Épaisseur de 0,5 à 12 pt.'); refresh(); return; }
          ctx.change('style.seriesStyles.' + key + '.lineWidthPt', n);
        })));
      }
      if (eff === 'line' || eff === 'area') {
        panel.appendChild(check('dm-series-markers', 'Afficher les marqueurs', !!st.showMarkers, function (v) { ctx.change('style.seriesStyles.' + key + '.showMarkers', v); }));
        if (st.showMarkers) panel.appendChild(field('Taille des marqueurs (pt)', num('dm-series-msize', st.markerSizePt || 5, 1, 20, 0.5, function (v) {
          var n = Number(v);
          if (!isFinite(n) || n < 1 || n > 20) { ctx.warn('Taille de 1 à 20 pt.'); refresh(); return; }
          var next = Object.assign({}, st); next.markerSizePt = n;
          ctx.apply({ ok: true, path: 'style.seriesStyles.' + key, value: next });
        })));
      }
      if (isXY) {
        panel.appendChild(check('dm-series-points', 'Afficher les points', st.showMarkers !== false, function (v) { ctx.apply(O.setScatterSeries(ctx.element(), key, 'showMarkers', v)); }, !st.showLine, 'Reliez les points avant de masquer les marqueurs.'));
        panel.appendChild(field('Taille des points (pt)', num('dm-series-psize', st.markerSizePt || 5, 1, 20, 0.5, function (v) {
          var n = Number(v);
          if (!isFinite(n) || n < 1 || n > 20) { ctx.warn('Taille de 1 à 20 pt.'); refresh(); return; }
          ctx.apply(O.setScatterSeries(ctx.element(), key, 'markerSizePt', n));
        })));
        panel.appendChild(check('dm-series-join', 'Relier les points', !!st.showLine, function (v) { ctx.apply(O.setScatterSeries(ctx.element(), key, 'showLine', v)); }));
      }
      node.appendChild(panel);
      var foot = h('div', 'dm-seriesmenu__foot');
      foot.appendChild(h('span', null, 'Modifications directes'));
      if (ctx.reset) {
        var back = h('button', 'dm-ui-btn', 'Réinitialiser'); back.type = 'button'; back.id = 'dm-series-reset';
        back.title = 'Rétablir les valeurs d\'origine de cette personnalisation (état à l\'ouverture)';
        back.addEventListener('click', function () { ctx.reset(); });
        foot.appendChild(back);
      }
      var done = h('button', 'dm-ui-btn dm-ui-btn--primary', 'Terminé'); done.type = 'button'; done.id = 'dm-series-done';
      done.addEventListener('click', function () { ctx.close(); });
      foot.appendChild(done);
      node.appendChild(foot);
    }
    var show = guarded(node, refresh);
    show();
    return { node: node, refresh: show };
  }

  function createPie(ctx) {
    var node = h('div', 'dm-axesmenu'); node.setAttribute('role', 'group'); node.setAttribute('aria-label', 'Réglages du graphique');
    function refresh() {
      var e = ctx.element(), O = ops();
      node.textContent = '';
      var kind = e && O.chartTypeOf(e);
      if (!e || (kind !== 'pie' && kind !== 'doughnut' && kind !== 'halfDoughnut')) {
        node.appendChild(h('p', 'dm-axesmenu__hint', 'Réservé aux camemberts, anneaux et demi-anneaux.')); return;
      }
      var p = e.style.pie || {}, half = kind === 'halfDoughnut', ring = e.content.chartType === 'doughnut';
      var head = h('div', 'dm-axesmenu__head');
      head.appendChild(h('strong', null, 'Réglages du graphique'));
      node.appendChild(head);
      var panel = h('div', 'dm-axesmenu__panel');
      if (!half) panel.appendChild(field('Angle de départ (°)', num('dm-pie-angle', p.startAngleDeg || 0, 0, 359, 1, function (v) {
        ctx.apply(O.setPieOption(ctx.element(), 'startAngleDeg', Number(v)));
      })));
      if (ring) {
        var shown = Math.round((half ? 1 - (p.holeRatio == null ? 0.5 : p.holeRatio) : (p.holeRatio == null ? 0.5 : p.holeRatio)) * 100);
        panel.appendChild(field(half ? 'Épaisseur du demi-anneau (%)' : 'Taille du trou central (%)', num('dm-pie-hole', shown, 10, 90, 1, function (v) {
          var n = Number(v);
          ctx.apply(O.setPieOption(ctx.element(), 'holeRatio', half ? 1 - n / 100 : n / 100));
        })));
      }
      panel.appendChild(field('Ordre des parts', select('dm-pie-sort', [['none', 'Ordre des données'], ['desc', 'Décroissant'], ['asc', 'Croissant']], p.sort || 'none', function (v) {
        ctx.apply(O.setPieOption(ctx.element(), 'sort', v));
      })));
      node.appendChild(panel);
      var foot = h('div', 'dm-seriesmenu__foot');
      var done = h('button', 'dm-ui-btn dm-ui-btn--primary', 'Terminé'); done.type = 'button'; done.id = 'dm-pie-done';
      done.addEventListener('click', function () { ctx.close(); });
      foot.appendChild(done);
      node.appendChild(foot);
    }
    var show = guarded(node, refresh);
    show();
    return { node: node, refresh: show };
  }

  DM.workspace.seriesMenu = Object.freeze({ create: createSeries });
  DM.workspace.pieMenu = Object.freeze({ create: createPie });
})(window.DeckMaker = window.DeckMaker || {});
