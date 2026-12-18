/* ==========================================================================
   Trame — P10-11 : menu « Axes » du ruban Création de graphique (menu flottant, onglets Axe X / Axe Y).
   Contenu construit en DOM, réglages écrits par le Workspace (ctx.change / ctx.apply : mêmes commandes, une entrée Annuler par
   réglage). Axe X complet (P10-11) ; Axe Y : commandes existantes reprises telles quelles (afficher, titre, min, max) jusqu'à P10-12.
   Aucune donnée n'est jamais modifiée : seuls style.axisX / style.axisY changent.
   ========================================================================== */
(function (DM) {
  'use strict';
  DM.workspace = DM.workspace || {};
  var DATE_FORMATS = [['monthYear', 'Mois abrégé + année'], ['full', 'Mois complet + année'], ['day', 'Jour / mois / année'], ['year', 'Année']];
  var CAT_FORMATS = [['full', 'Nom complet'], ['short', 'Nom abrégé']];
  var UNITS = [['days', 'Jours'], ['months', 'Mois'], ['years', 'Années']];
  var KIND_LABEL = { date: 'Dates', category: 'Catégories', number: 'Nombres' };

  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; }
  function get(o, path) { return path.split('.').reduce(function (a, k) { return a === null || a === undefined ? undefined : a[k]; }, o); }

  /** ctx : { element(): chart courant, change(path, value), apply(opResult), openPanel(), tab: 'x' | 'y' initial } */
  function create(ctx) {
    var node = h('div', 'dm-axesmenu'), state = { tab: ctx.tab || 'x' }, focusKey = null;
    node.setAttribute('role', 'group'); node.setAttribute('aria-label', 'Axes du graphique');

    function field(label, control, wide, tip) {
      var f = h('div', 'dm-axesmenu__field' + (wide ? ' dm-axesmenu__field--wide' : ''));
      var l = h('label', 'dm-axesmenu__label', label); f.appendChild(l); f.appendChild(control);
      if (tip) f.title = tip;
      return f;
    }
    function id(key) { return 'dm-ax-' + key; }
    function toggle(key, label, on, onChange, disabled, tip) {
      var w = h('label', 'dm-axesmenu__check'), i = h('input'); i.type = 'checkbox'; i.checked = !!on; i.disabled = !!disabled; i.id = id(key); i.setAttribute('data-dm-ax', key);
      i.addEventListener('change', function () { focusKey = key; onChange(i.checked); });
      w.appendChild(i); w.appendChild(h('span', null, label)); if (tip) w.title = tip;
      return w;
    }
    function select(key, options, value, onChange, disabled) {
      var s = h('select', 'dm-ui-select dm-axesmenu__ctl'); s.id = id(key); s.setAttribute('data-dm-ax', key); s.disabled = !!disabled;
      options.forEach(function (o) { var op = h('option', null, o[1]); op.value = o[0]; s.appendChild(op); });
      s.value = value === null || value === undefined ? options[0][0] : String(value);
      s.addEventListener('change', function () { focusKey = key; onChange(s.value); });
      return s;
    }
    function input(key, type, value, placeholder, onChange, disabled, extra) {
      var i = h('input', 'dm-ui-input dm-axesmenu__ctl'); i.type = type; i.id = id(key); i.setAttribute('data-dm-ax', key); i.disabled = !!disabled;
      if (value !== null && value !== undefined) i.value = String(value);
      if (placeholder) i.placeholder = placeholder;
      Object.keys(extra || {}).forEach(function (k) { i.setAttribute(k, extra[k]); });
      i.addEventListener('change', function () { focusKey = null; onChange(i.value); });   // champs texte / nombre : pas de reprise du focus (Tab / Entrée)
      return i;
    }
    function column(title) { var c = h('section', 'dm-axesmenu__col'); c.appendChild(h('h4', 'dm-axesmenu__coltitle', title)); return c; }
    function num(v) { var n = Number(String(v).replace(',', '.')); return String(v).trim() === '' || !isFinite(n) ? null : n; }

    /** P11-29 : « Trait de l'axe » (afficher, couleur, épaisseur, type de ligne) — le TRAIT seul ; graduations, valeurs, titres, échelles et quadrillage
        restent inchangés. Écrit style.<axe>.line (facultatif : un réglage = une clé) ; présence historique : X et Y2 visibles, Y principal masqué (nuage : visible). */
    function lineBlock(col, key, ax, defShow, write) {
      var l = ax.line && typeof ax.line === 'object' ? ax.line : {}, on = typeof l.show === 'boolean' ? l.show : defShow;
      var put = function (k, v) { var n = Object.assign({}, l); if (v === null || v === undefined) delete n[k]; else n[k] = v; focusKey = null; write(Object.keys(n).length ? n : null); };
      var sub = h('h5', 'dm-axesmenu__subtitle', 'Trait de l’axe'); sub.setAttribute('data-dm-ax-line', key + '-title'); col.appendChild(sub);
      col.appendChild(toggle(key + '-line-show', 'Afficher le trait', on, function (v) { put('show', v); }, false, 'Masque ou affiche seulement le trait : graduations, valeurs, titre et quadrillage restent affichés'));
      var P = DM.workspace.colorPalette, color = typeof l.color === 'string' ? l.color : null, sw = h('div', 'dm-gridmenu__swatches');
      sw.setAttribute('role', 'group'); sw.setAttribute('aria-label', 'Couleur du trait de l’axe');
      var auto = h('button', 'dm-gridmenu__auto', 'Auto'); auto.type = 'button'; auto.id = id(key + '-line-auto'); auto.setAttribute('data-dm-ax', key + '-line-auto');
      auto.setAttribute('aria-pressed', String(color === null)); auto.title = 'Couleur par défaut du trait (thème)'; auto.disabled = !on;
      auto.addEventListener('click', function () { put('color', null); });
      sw.appendChild(auto);
      var trigger = h('button', 'dm-palette-trigger'); trigger.type = 'button'; trigger.id = id(key + '-line-color'); trigger.setAttribute('data-dm-ax', key + '-line-color');
      trigger.setAttribute('aria-haspopup', 'dialog'); trigger.disabled = !on; trigger.style.background = color || 'transparent';
      trigger.title = color ? 'Couleur du trait — ' + color : 'Couleur du trait — automatique'; trigger.setAttribute('aria-label', 'Couleur du trait de l’axe : palette Trame');
      trigger.addEventListener('click', function () {
        P.open({ anchor: trigger, container: node.closest('.dm-workspace-root') || document.body, family: 'line', title: 'Couleur du trait de l’axe', current: color,
          onPick: function (c) { if (!c) return; if (P.remember) P.remember('line', c); put('color', c); var t = node.querySelector('[data-dm-ax="' + key + '-line-color"]'); if (t) t.focus(); } });
      });
      sw.appendChild(trigger);
      col.appendChild(field('Couleur', sw));
      var wv = typeof l.widthPt === 'number' ? l.widthPt : '', wopts = [['', 'Normale — 0,9 pt']].concat(GRID_WIDTHS);
      if (wv !== '' && !GRID_WIDTHS.some(function (o) { return o[0] === wv; })) wopts.push([wv, String(wv).replace('.', ',') + ' pt']);
      col.appendChild(field('Épaisseur', select(key + '-line-width', wopts, wv, function (v) { put('widthPt', v === '' ? null : Number(v)); }, !on)));
      col.appendChild(field('Type de ligne', select(key + '-line-dash', GRID_DASHES.map(function (o) { return [o[0], o[1]]; }), l.dash || 'solid', function (v) { put('dash', v === 'solid' ? null : v); }, !on)));
    }

    function axisXBody(e) {
      var ax = (e.style && e.style.axisX) || {}, kind = e.content.xKind, tk = ax.ticks || {}, isDate = kind === 'date', isNum = kind === 'number', isCat = kind === 'category';
      var body = h('div', 'dm-axesmenu__cols');
      var c1 = column('Axe horizontal');
      c1.appendChild(toggle('x-show', 'Afficher l\'axe', ax.show !== false, function (v) { ctx.change('style.axisX.show', v); }));
      c1.appendChild(field('Titre', input('x-title', 'text', ax.title || '', 'Non renseigné', function (v) { ctx.change('style.axisX.title', v.trim() === '' ? null : v); }, false, { maxlength: '160' }), true));
      var badge = h('span', 'dm-axesmenu__badge', KIND_LABEL[kind] || kind); badge.title = 'Type réel des abscisses (détecté dans le graphique, jamais déduit du texte)';
      c1.appendChild(field('Type détecté', badge));
      if (isDate) c1.appendChild(field('Libellés', select('x-labelFormat', DATE_FORMATS, ax.labelFormat || 'monthYear', function (v) { ctx.change('style.axisX.labelFormat', v); })));
      else if (isCat) c1.appendChild(field('Libellés', select('x-labelFormat', CAT_FORMATS, ax.labelFormat || 'full', function (v) { ctx.change('style.axisX.labelFormat', v); })));
      else c1.appendChild(field('Décimales', select('x-decimals', [0, 1, 2, 3, 4].map(function (n) { return [String(n), String(n)]; }), get(ax, 'format.decimals') === undefined ? 1 : get(ax, 'format.decimals'),
        function (v) { ctx.change('style.axisX.format.decimals', Number(v)); })));
      if (isDate) c1.appendChild(field('Échelle', select('x-timeScale', [['time', 'Proportionnelle au temps'], ['index', 'Une bande par observation']], ax.timeScale === 'time' ? 'time' : 'index',
        function (v) { ctx.change('style.axisX.timeScale', v); }), false, 'Proportionnelle : l\'écart entre deux observations suit l\'écart réel entre leurs dates. Par observation : espacement historique.'));
      var c2 = column('Limites');
      var noLimits = isCat ? 'Sans objet pour des catégories' : null;
      var limitHint = h('p', 'dm-axesmenu__hint'); limitHint.setAttribute('data-dm-ax', 'x-limit-hint'); limitHint.setAttribute('role', 'alert');
      ['min', 'max'].forEach(function (w) {
        var auto = ax[w] === null || ax[w] === undefined;
        var row = h('div', 'dm-axesmenu__row');
        row.appendChild(toggle('x-' + w + '-auto', w === 'min' ? 'Minimum auto' : 'Maximum auto', auto, function (v) {
          if (v) { if (isNum) ctx.apply(DM.workspace.ops07.setAxisXBound(ctx.element(), w, null)); else ctx.change('style.axisX.' + w, null); }
          else { var cur = ctx.element().content.series || [], pts = []; cur.forEach(function (s) { (s.cachedPoints || []).forEach(function (p) { pts.push(p.x); }); });
            var seed = isNum ? Math.min.apply(null, pts.filter(function (x) { return typeof x === 'number'; }).concat(0)) : (pts.slice().sort()[w === 'min' ? 0 : pts.length - 1] || null);
            var otherB = ax[w === 'min' ? 'max' : 'min'];
            if (isNum) {   // D10 : la valeur initiale reste compatible avec l'autre borne manuelle (minimum < maximum)
              var init = w === 'min' ? seed : Math.max.apply(null, pts.filter(function (x) { return typeof x === 'number'; }).concat(1));
              if (typeof otherB === 'number') init = w === 'min' ? Math.min(init, otherB - 1) : Math.max(init, otherB + 1);
              ctx.apply(DM.workspace.ops07.setAxisXBound(ctx.element(), w, init));
            } else ctx.change('style.axisX.' + w, seed); }
        }, !!noLimits, noLimits));
        row.appendChild(input('x-' + w, isDate ? 'date' : 'number', auto ? '' : ax[w], 'Auto', function (v) {
          var other = ax[w === 'min' ? 'max' : 'min'];
          if (isNum && num(v) !== null && typeof other === 'number' && (w === 'min' ? num(v) >= other : num(v) <= other)) {
            limitHint.textContent = 'Le minimum doit être strictement inférieur au maximum : valeur refusée.';
            return;
          }
          limitHint.textContent = '';
          if (isNum) ctx.apply(DM.workspace.ops07.setAxisXBound(ctx.element(), w, num(v)));
          else ctx.change('style.axisX.' + w, v === '' ? null : v);
        }, auto || !!noLimits, isNum ? { step: 'any' } : {}));
        c2.appendChild(row);
      });
      c2.appendChild(limitHint);
      var pile = c2;
      if (isDate) {   // P12-30 : « Disposition des libellés », directement sous « Limites » (POC V3)
        pile = h('div', 'dm-axesmenu__stack'); pile.appendChild(c2); pile.appendChild(labelLayoutBlock(e, ax));
      }
      var c3 = column('Graduations');
      // un réglage = une entrée Annuler ; axe numérique : la première écriture d'un objet ticks pose minorMode « none » (modifier le principal n'active pas le secondaire)
      function T(key, value) {
        if (!isNum) { ctx.change('style.axisX.ticks.' + key, value); return; }
        var t = Object.assign({}, ax.ticks || { minorMode: 'none' });
        if (value === null) delete t[key]; else t[key] = value;
        ctx.change('style.axisX.ticks', Object.keys(t).length ? t : null);
      }
      var tickHint = h('p', 'dm-axesmenu__hint'); tickHint.setAttribute('data-dm-ax', 'x-tick-hint'); tickHint.setAttribute('role', 'alert');
      c3.appendChild(field('Répartition', select('x-tickMode', [['classic', 'Automatique classique'], ['smart', 'Automatique intelligent']], tk.mode || 'classic', function (v) { T('mode', v); }), true,
        'Classique : depuis la première observation. Intelligent : ancré sur la dernière observation réellement présente.'));
      c3.appendChild(toggle('x-keepLast', 'Dernier libellé prioritaire', tk.keepLast !== false, function (v) { T('keepLast', v); }, tk.mode !== 'smart',
        'Garde la dernière observation visible (mode intelligent). Jamais de date du jour ni d\'observation ajoutée.'));
      [['major', 'Principal'], ['minor', 'Secondaire']].forEach(function (g) {
        if (isNum && g[0] === 'minor') {   // D11-B : trois choix Aucune / Automatique / Personnalisée (axe numérique)
          var cur = tk.minorMode || (typeof tk.minorStep === 'number' && tk.minorStep > 0 ? 'custom' : (ax.ticks ? 'auto' : 'none')), mrow = h('div', 'dm-axesmenu__row');
          mrow.appendChild(select('x-minor-mode', [['none', 'Secondaire : aucune'], ['auto', 'Secondaire : automatique'], ['custom', 'Secondaire : personnalisée']], cur, function (v) {
            tickHint.textContent = '';
            var t = Object.assign({}, ax.ticks || {}); t.minorMode = v;
            if (v === 'custom') { if (!(typeof t.minorStep === 'number' && t.minorStep > 0)) t.minorStep = 1; } else delete t.minorStep;
            ctx.change('style.axisX.ticks', t);
          }));
          mrow.appendChild(input('x-minor-step', 'number', cur === 'custom' ? tk.minorStep : '', 'Intervalle', function (v) {
            if (num(v) === null || !(num(v) > 0)) { tickHint.textContent = 'Intervalle strictement positif attendu : valeur refusée.'; return; }
            tickHint.textContent = '';
            var t = Object.assign({}, ax.ticks || {}); t.minorMode = 'custom'; t.minorStep = num(v);
            ctx.change('style.axisX.ticks', t);
          }, cur !== 'custom', { min: '0', step: 'any' }));
          c3.appendChild(mrow);
          return;
        }
        var step = tk[g[0] + 'Step'], auto = isNum && g[0] === 'minor' ? (!!ax.ticks && (step === null || step === undefined)) : (step === null || step === undefined), row = h('div', 'dm-axesmenu__row');
        row.appendChild(toggle('x-' + g[0] + '-auto', g[1] + ' auto', auto, function (v) {
          if (isNum && g[0] === 'minor' && v) {   // D11 : automatique = intervalle secondaire absent MAIS réglages de graduations présents (la clé null n'est jamais conservée)
            ctx.change('style.axisX.ticks.minorStep', null);
            var cur = ctx.element(); if (!(cur.style.axisX && cur.style.axisX.ticks)) ctx.change('style.axisX.ticks.mode', 'classic');
            return;
          }
          T(g[0] + 'Step', v ? null : (isDate ? (g[0] === 'major' ? 3 : 1) : (g[0] === 'major' ? 2 : 1)));
          if (!v && isDate && !tk[g[0] + 'Unit']) ctx.change('style.axisX.ticks.' + g[0] + 'Unit', 'months');
        }, false, isNum ? 'Intervalle numérique strictement positif (au plus 200 graduations, sinon automatique).' : null));
        row.appendChild(input('x-' + g[0] + '-step', 'number', auto ? '' : step, isNum && g[0] === 'minor' ? 'Aucune' : 'Auto', function (v) { T(g[0] + 'Step', num(v) !== null && num(v) > 0 ? num(v) : null); }, auto, isNum ? { min: '0', step: 'any' } : { min: '1', step: '1' }));
        if (isDate) row.appendChild(select('x-' + g[0] + '-unit', UNITS, tk[g[0] + 'Unit'] || 'months', function (v) { ctx.change('style.axisX.ticks.' + g[0] + 'Unit', v); }, auto));
        c3.appendChild(row);
      });
      c3.appendChild(tickHint);
      lineBlock(c1, 'x', ax, true, function (v) { ctx.change('style.axisX.line', v); });   // P11-29
      body.appendChild(c1); body.appendChild(pile); body.appendChild(c3);
      return body;
    }
    /* P12-30 : densité, orientation, taille des libellés d'un axe de dates. Réglages absents = automatique (clé supprimée). */
    function labelLayoutBlock(e, ax) {
      var lay = ax.labelLayout || {}, col = column('Disposition des libellés'), manual = typeof lay.fontSizePt === 'number';
      function put(patch) {
        var cur = ctx.element().style.axisX || {}, next = Object.assign({}, cur.labelLayout || {}, patch);
        Object.keys(next).forEach(function (k) { var v = next[k]; if (v === null || v === 'auto' || (k === 'minFontPt' && v === 7)) delete next[k]; });
        ctx.change('style.axisX.labelLayout', Object.keys(next).length ? next : null);
      }
      col.appendChild(field('Densité', select('x-layout-density', [['auto', 'Automatique'], ['sparse', 'Aérée'], ['dense', 'Dense']], lay.density || 'auto',
        function (v) { put({ density: v }); }), false, 'Aérée : au moins deux mois entre deux repères. Dense : marges resserrées, sans chevauchement.'));
      col.appendChild(field('Orientation', select('x-layout-angle', [['auto', 'Automatique'], ['0', 'Horizontale (0°)'], ['30', 'Inclinée (30°)'], ['45', 'Inclinée (45°)'], ['60', 'Inclinée (60°)']],
        typeof lay.angle === 'number' ? String(lay.angle) : 'auto', function (v) { put({ angle: v === 'auto' ? v : Number(v) }); })));
      var ls = ax.labelStyle || {}, courante = typeof ls.fontSizePt === 'number' ? ls.fontSizePt : Math.round((e.style.fontSizePt || 11) * 0.85 * 2) / 2;
      col.appendChild(field('Taille de police', select('x-layout-fontmode', [['auto', 'Automatique'], ['manual', 'Personnalisée']], manual ? 'manual' : 'auto',
        function (v) { put({ fontSizePt: v === 'manual' ? Math.min(24, Math.max(6, Math.round(courante))) : null }); })));
      var sizes = (manual ? [6, 7, 8, 9, 10, 11, 12, 14] : [6, 7, 8, 9, 10, 11, 12]), valeur = manual ? lay.fontSizePt : (lay.minFontPt || 7);
      if (sizes.indexOf(valeur) === -1) { sizes = sizes.concat(valeur).sort(function (a, b) { return a - b; }); }
      col.appendChild(field(manual ? 'Taille (pt)' : 'Taille minimale (pt)', select('x-layout-font', sizes.map(function (n) { return [String(n), String(n)]; }), valeur,
        function (v) { put(manual ? { fontSizePt: Number(v) } : { minFontPt: Number(v) }); })));
      var hint = h('p', 'dm-axesmenu__hint'); hint.setAttribute('data-dm-ax', 'x-layout-effective'); hint.textContent = 'Calcul en cours…';
      col.appendChild(hint);
      setTimeout(function () { hint.textContent = effectiveLayout(e.elementId); }, 60);
      return col;
    }
    /** Résumé de la disposition réellement dessinée (lue sur le graphique de la slide). */
    function effectiveLayout(elementId) {
      var g = document.querySelector('.dm-workspace-slide [data-dm-element-id="' + elementId + '"] [data-dm-layout]');
      if (!g) return 'Axe masqué ou dates non croissantes : disposition historique.';
      var v = g.getAttribute('data-dm-layout').split('|'), step = Number(v[3]);
      var unit = { obs: step > 1 ? 'toutes les ' + step + ' observations' : 'chaque observation', days: step > 1 ? 'tous les ' + step + ' jours' : 'chaque jour',
        weeks: step > 1 ? 'toutes les ' + step + ' semaines' : 'chaque semaine', months: step > 1 ? 'tous les ' + step + ' mois' : 'chaque mois',
        years: step > 1 ? 'tous les ' + step + ' ans' : 'chaque année' }[v[2]];
      if (v[4] !== 'ok') return 'Place insuffisante avec ces réglages : un seul repère.';
      return 'Retenu : ' + (v[0] === '0' ? 'horizontal' : v[0] + '°') + ' · ' + String(v[1]).replace('.', ',') + ' pt' + (unit ? ' · ' + unit : '');
    }
    function axisYBody(e) {
      var ay = e.style.axisY || {}, tk = ay.ticks || {}, body = h('div', 'dm-axesmenu__cols');
      var type = e.content.chartType, fmt = ay.format || { kind: 'number', decimals: 1, currency: null };
      var RB = DM.workspace.charts.rebased(e.content, e.style), shown = RB.content.series || [];   // base 100 : valeurs dessinées (amorces et échelles)
      var c1 = column(type === 'bar' ? 'Axe des valeurs' : 'Axe vertical');
      c1.appendChild(toggle('y-show', 'Afficher l\'axe', ay.show !== false, function (v) { ctx.change('style.axisY.show', v); }));
      c1.appendChild(field('Titre', input('y-title', 'text', ay.title || '', 'Non renseigné', function (v) { ctx.change('style.axisY.title', v.trim() === '' ? null : v); }, false, { maxlength: '160' }), true));
      // Limites : automatique ou manuel, indépendamment (une borne manuelle n'est jamais modifiée ; l'autre s'adapte)
      var c2 = column('Limites'), limitHint = h('p', 'dm-axesmenu__hint'); limitHint.setAttribute('data-dm-ax', 'y-limit-hint'); limitHint.setAttribute('role', 'alert');
      ['min', 'max'].forEach(function (w) {
        var auto = ay[w] === null || ay[w] === undefined, row = h('div', 'dm-axesmenu__row'), other = ay[w === 'min' ? 'max' : 'min'];
        row.appendChild(toggle('y-' + w + '-auto', w === 'min' ? 'Minimum auto' : 'Maximum auto', auto, function (v) {
          limitHint.textContent = '';
          if (v) { ctx.change('style.axisY.' + w, null); return; }
          var vals = []; shown.forEach(function (s) { (s.cachedPoints || []).forEach(function (p) { if (typeof p.y === 'number' && isFinite(p.y)) vals.push(p.y); }); });
          var sc = DM.workspace.charts.computeScale(vals.length ? vals : [0], ['column', 'bar', 'area'].indexOf(type) !== -1, null, null), init = w === 'min' ? sc.min : sc.max;
          if (typeof other === 'number') { var gap = Math.max(1, Math.abs(other) * 1e-3); init = w === 'min' ? Math.min(init, other - gap) : Math.max(init, other + gap); }
          ctx.change('style.axisY.' + w, init);
        }));
        row.appendChild(input('y-' + w, 'number', auto ? '' : ay[w], 'Auto', function (v) {
          var n = num(v);
          if (n !== null && typeof other === 'number' && (w === 'min' ? n >= other : n <= other)) { limitHint.textContent = 'Le minimum doit être strictement inférieur au maximum : valeur refusée.'; return; }
          limitHint.textContent = '';
          ctx.change('style.axisY.' + w, n);
        }, auto, { step: 'any' }));
        c2.appendChild(row);
      });
      c2.appendChild(limitHint);
      // Graduations : principal automatique / manuel ; secondaire Aucune / Automatique / Personnalisée (même schéma que l'axe X numérique)
      var c3 = column('Graduations'), tickHint = h('p', 'dm-axesmenu__hint'); tickHint.setAttribute('data-dm-ax', 'y-tick-hint'); tickHint.setAttribute('role', 'alert');
      function TY(key, value) {   // un réglage = une entrée Annuler ; la première écriture d'un objet ticks pose minorMode « none » (le principal n'active pas le secondaire)
        var t = Object.assign({}, ay.ticks || { minorMode: 'none' });
        if (value === null) delete t[key]; else t[key] = value;
        ctx.change('style.axisY.ticks', Object.keys(t).length ? t : null);
      }
      var CH = DM.workspace.charts, yVals = [], zeroY = ['column', 'bar', 'area'].indexOf(type) !== -1;
      var stY = e.style.seriesStyles || {}, avecY2 = !!(e.style.axisY2 && typeof e.style.axisY2 === 'object');
      shown.forEach(function (s) {   // D3-D : comme le moteur, seules les séries de l'axe principal portent son échelle
        var ss = stY[s.seriesKey] || {};
        if (avecY2 && ss.axis === 'secondary') return;
        if (type !== 'bar' && ss.chartType && ss.chartType !== 'line') zeroY = true;
        (s.cachedPoints || []).forEach(function (p) { if (typeof p.y === 'number' && isFinite(p.y)) yVals.push(p.y); });
      });
      var scNow = CH.computeScale(yVals.length ? yVals : [0], zeroY, ay.min, ay.max);
      var scEff = CH.computeScale(yVals.length ? yVals : [0], zeroY, ay.min, ay.max, false, CH.yMajorStep(ay));   // échelle réellement dessinée
      var stepOk = function (v) { return CH.validStep(v, scNow.min, scNow.max) !== null; };
      var minorOk = function (v) { return CH.validStep(v, scEff.min, scEff.max) !== null; };
      var INCOMPAT = 'Intervalle incompatible avec l\'échelle (supérieur à l\'amplitude ou plus de 200 graduations) : valeur refusée.';
      var major = tk.majorStep, majorAuto = !(typeof major === 'number' && major > 0), mrow = h('div', 'dm-axesmenu__row');
      mrow.appendChild(toggle('y-major-auto', 'Principal auto', majorAuto, function (v) { tickHint.textContent = ''; TY('majorStep', v ? null : 1); }));
      mrow.appendChild(input('y-major-step', 'number', majorAuto ? '' : major, 'Auto', function (v) {
        if (num(v) === null || !(num(v) > 0)) { tickHint.textContent = 'Intervalle strictement positif attendu : valeur refusée.'; return; }
        if (!stepOk(num(v))) { tickHint.textContent = INCOMPAT; return; }
        tickHint.textContent = ''; TY('majorStep', num(v));
      }, majorAuto, { min: '0', step: 'any' }));
      c3.appendChild(mrow);
      var cur = tk.minorMode || (typeof tk.minorStep === 'number' && tk.minorStep > 0 ? 'custom' : 'none'), nrow = h('div', 'dm-axesmenu__row');
      nrow.appendChild(select('y-minor-mode', [['none', 'Secondaire : aucune'], ['auto', 'Secondaire : automatique'], ['custom', 'Secondaire : personnalisée']], cur, function (v) {
        tickHint.textContent = '';
        var t = Object.assign({}, ay.ticks || {}); t.minorMode = v;
        if (v === 'custom') { if (!(typeof t.minorStep === 'number' && t.minorStep > 0)) t.minorStep = 1; } else delete t.minorStep;
        ctx.change('style.axisY.ticks', t);
      }));
      nrow.appendChild(input('y-minor-step', 'number', cur === 'custom' ? tk.minorStep : '', 'Intervalle', function (v) {
        if (num(v) === null || !(num(v) > 0)) { tickHint.textContent = 'Intervalle strictement positif attendu : valeur refusée.'; return; }
        if (!minorOk(num(v))) { tickHint.textContent = INCOMPAT; return; }
        tickHint.textContent = '';
        var t = Object.assign({}, ay.ticks || {}); t.minorMode = 'custom'; t.minorStep = num(v);
        ctx.change('style.axisY.ticks', t);
      }, cur !== 'custom', { min: '0', step: 'any' }));
      // intervalle enregistré devenu incompatible (nouvelles données, nouvelles limites) : CONSERVÉ, mais graduations automatiques — signalé
      // D3-D : le message décrit l'état EFFECTIF calculé par le moteur (yMinorInfo), jamais un repli qui ne serait pas dessiné
      var minorEff = CH.yMinorInfo(scEff, ay).mode, msgs = [];
      if (!majorAuto && !stepOk(major)) msgs.push('Intervalle enregistré incompatible avec l\'échelle actuelle : graduations automatiques utilisées (réglage conservé).');
      if (minorEff === 'fallback') msgs.push('Intervalle secondaire personnalisé temporairement inapplicable : graduations secondaires automatiques affichées (réglage conservé, réappliqué dès que l\'échelle le permet).');
      if (minorEff === 'impossible') msgs.push('Intervalle secondaire personnalisé inapplicable et aucun intervalle automatique compatible : aucune graduation secondaire affichée (réglage conservé).');
      if (msgs.length) {
        tickHint.textContent = msgs.join(' ');
        tickHint.setAttribute('data-dm-ax-fallback', minorEff === 'impossible' ? 'impossible' : '1');
      }
      tickHint.setAttribute('data-dm-minor-y-mode', minorEff);
      c3.appendChild(nrow); c3.appendChild(tickHint);
      // Format des valeurs : affichage seul (jamais de modification des valeurs brutes, aucune conversion de devise)
      var c4 = column('Format des valeurs');
      var kinds = [['number', 'Nombre'], ['percent', 'Pourcentage'], ['bps', 'Points de base'], ['currency', 'Devise']];
      var kindSel = select('y-format-kind', kinds, kinds.some(function (k) { return k[0] === fmt.kind; }) ? fmt.kind : 'number', function (v) {
        ctx.change('style.axisY.format', { kind: v, decimals: typeof fmt.decimals === 'number' ? fmt.decimals : 1, currency: v === 'currency' ? (fmt.currency || 'EUR') : null });
      });
      c4.appendChild(field('Format', kindSel, false, 'Affichage seulement : les valeurs ne sont jamais modifiées. Pourcentage : la valeur 12,5 s\'affiche 12,5 % (points de pourcentage, convention de Trame) ; Devise : symbole sans conversion.'));
      c4.appendChild(field('Décimales', select('y-format-decimals', [0, 1, 2, 3, 4].map(function (n) { return [String(n), String(n)]; }), typeof fmt.decimals === 'number' ? Math.min(4, Math.max(0, fmt.decimals)) : 1, function (v) {
        ctx.change('style.axisY.format', { kind: fmt.kind || 'number', decimals: Number(v), currency: fmt.kind === 'currency' ? (fmt.currency || 'EUR') : null });
      })));
      c4.appendChild(field('Devise', select('y-format-currency', ['EUR', 'USD', 'GBP', 'CHF', 'JPY'].map(function (c) { return [c, c]; }), fmt.currency || 'EUR', function (v) {
        ctx.change('style.axisY.format', { kind: 'currency', decimals: typeof fmt.decimals === 'number' ? fmt.decimals : 1, currency: v });
      }, fmt.kind !== 'currency')));
      // Base 100 (style.rebase) : affichage seul ; chaque courbe ou aire part de 100 au premier point visible (limites de l'axe X comprises)
      var canRebase = DM.workspace.charts.rebaseApplicable(e.content, e.style), rebaseOn = e.style.rebase === true;
      c4.appendChild(toggle('y-rebase', 'Base 100', rebaseOn, function (v) {
        ctx.changeStyle(function (st) { if (v) st.rebase = true; else delete st.rebase; });
      }, !canRebase && !rebaseOn, canRebase
        ? 'Affichage seulement : chaque courbe ou aire vaut 100 à son premier point visible (valeurs enregistrées inchangées ; format nombre imposé)'
        : 'Base 100 réservée aux courbes et aires non empilées'));
      lineBlock(c1, 'y', ay, type === 'scatter', function (v) { ctx.change('style.axisY.line', v); });   // P11-29
      body.appendChild(c1); body.appendChild(c2); body.appendChild(c3); body.appendChild(c4);
      return body;
    }

    /** P11-26 : axe Y secondaire. Propriétés déjà prises en charge par setAxisY2 (affichage, titre, bornes, format). Pas de graduations : le modèle n'en a pas. */
    function axisY2Body(e) {
      var a = e.style.axisY2;
      if (!a || typeof a !== 'object') {
        var empty = h('p', 'dm-axesmenu__hint', 'Aucun axe secondaire : affectez une série à l\'axe Y secondaire dans Modifier les séries.');
        return empty;
      }
      var fmt = a.format || { kind: 'number', decimals: 1, currency: null }, body = h('div', 'dm-axesmenu__cols');
      var c1 = column('Axe vertical droit');
      c1.appendChild(toggle('y2-show', 'Afficher l\'axe', a.show !== false, function (v) { ctx.apply(DM.workspace.ops07.setAxisY2(ctx.element(), 'show', v)); }));
      c1.appendChild(field('Titre', input('y2-title', 'text', a.title || '', 'Non renseigné', function (v) {
        ctx.apply(DM.workspace.ops07.setAxisY2(ctx.element(), 'title', v.trim() === '' ? null : v));
      }, false, { maxlength: '160' }), true));
      var c2 = column('Limites'), limitHint = h('p', 'dm-axesmenu__hint'); limitHint.setAttribute('data-dm-ax', 'y2-limit-hint'); limitHint.setAttribute('role', 'alert');
      ['min', 'max'].forEach(function (w) {
        var auto = a[w] === null || a[w] === undefined, row = h('div', 'dm-axesmenu__row'), other = a[w === 'min' ? 'max' : 'min'];
        row.appendChild(toggle('y2-' + w + '-auto', w === 'min' ? 'Minimum auto' : 'Maximum auto', auto, function (v) {
          limitHint.textContent = '';
          if (v) { ctx.apply(DM.workspace.ops07.setAxisY2(ctx.element(), w, null)); return; }
          var init = w === 'min' ? 0 : 1;
          if (typeof other === 'number') init = w === 'min' ? Math.min(0, other - 1) : Math.max(1, other + 1);
          ctx.apply(DM.workspace.ops07.setAxisY2(ctx.element(), w, init));
        }));
        row.appendChild(input('y2-' + w, 'number', auto ? '' : a[w], 'Auto', function (v) {
          var n = num(v);
          if (n !== null && typeof other === 'number' && (w === 'min' ? n >= other : n <= other)) { limitHint.textContent = 'Le minimum doit être strictement inférieur au maximum : valeur refusée.'; return; }
          limitHint.textContent = '';
          ctx.apply(DM.workspace.ops07.setAxisY2(ctx.element(), w, n));
        }, auto, { step: 'any' }));
        c2.appendChild(row);
      });
      c2.appendChild(limitHint);
      var c4 = column('Format des valeurs');
      var kinds = [['number', 'Nombre'], ['percent', 'Pourcentage'], ['bps', 'Points de base'], ['currency', 'Devise']];
      c4.appendChild(field('Format', select('y2-format-kind', kinds, kinds.some(function (k) { return k[0] === fmt.kind; }) ? fmt.kind : 'number', function (v) {
        ctx.apply(DM.workspace.ops07.setAxisY2(ctx.element(), 'format.kind', v));
        if (v === 'currency') ctx.apply(DM.workspace.ops07.setAxisY2(ctx.element(), 'format.currency', fmt.currency || 'EUR'));
      })));
      c4.appendChild(field('Décimales', select('y2-format-decimals', [0, 1, 2, 3, 4].map(function (n) { return [String(n), String(n)]; }), typeof fmt.decimals === 'number' ? Math.min(4, Math.max(0, fmt.decimals)) : 1, function (v) {
        ctx.apply(DM.workspace.ops07.setAxisY2(ctx.element(), 'format.decimals', Number(v)));
      })));
      c4.appendChild(field('Devise', select('y2-format-currency', ['EUR', 'USD', 'GBP', 'CHF', 'JPY'].map(function (c) { return [c, c]; }), fmt.currency || 'EUR', function (v) {
        ctx.apply(DM.workspace.ops07.setAxisY2(ctx.element(), 'format.currency', v));
      }, fmt.kind !== 'currency')));
      if (ctx.resetY2) {
        var back = h('button', 'dm-ui-btn', 'Réinitialiser'); back.type = 'button'; back.id = 'dm-ax-y2-reset';
        back.title = 'Rétablir l\'axe secondaire tel qu\'à l\'ouverture';
        back.addEventListener('click', function () { ctx.resetY2(); });
        c1.appendChild(back);
      }
      lineBlock(c1, 'y2', a, true, function (v) { ctx.apply(DM.workspace.ops07.setAxisY2(ctx.element(), 'line', v)); });   // P11-29
      body.appendChild(c1); body.appendChild(c2); body.appendChild(c4);
      return body;
    }

    function refresh() {
      var e = ctx.element();
      node.textContent = '';
      if (!e || e.kind !== 'chart') { node.appendChild(h('p', 'dm-axesmenu__hint', 'Sélectionnez un graphique.')); return; }
      var hasY2 = !!(e.style.axisY2 && typeof e.style.axisY2 === 'object');
      if (state.tab === 'y2' && !hasY2) state.tab = 'y';
      var tabs = h('div', 'dm-axesmenu__tabs'); tabs.setAttribute('role', 'tablist');
      [['x', 'Axe X'], ['y', 'Axe Y'], ['y2', 'Y secondaire']].forEach(function (t) {
        var b = h('button', 'dm-axesmenu__tab', t[1]); b.type = 'button'; b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(state.tab === t[0])); b.setAttribute('data-dm-ax-tab', t[0]);
        if (t[0] === 'y2' && !hasY2) { b.disabled = true; b.title = 'Affectez d\'abord une série à l\'axe secondaire (Modifier les séries).'; }
        b.addEventListener('click', function () { if (b.disabled) return; state.tab = t[0]; focusKey = null; refresh(); });
        tabs.appendChild(b);
      });
      node.appendChild(tabs);
      node.appendChild(state.tab === 'x' ? axisXBody(e) : state.tab === 'y2' ? axisY2Body(e) : axisYBody(e));
      if (focusKey) { var f = node.querySelector('[data-dm-ax="' + focusKey + '"]'); if (f && !f.disabled) f.focus(); }
    }
    refresh();
    /* P11-26 D4 : pas de reconstruction tant qu'un bouton est enfoncé (blur d'un champ -> change -> refresh ne doit pas absorber le clic) */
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
    return { node: node, refresh: function () { if (down) { wait = true; return; } refresh(); } };
  }

  DM.workspace.axesMenu = Object.freeze({ create: create });

  /* ==========================================================================
     P10-13 : menu « Quadrillage » du ruban (même mécanisme flottant que le menu Axes). Deux directions indépendantes (affichage, espacement,
     lignes intermédiaires) et une section Apparence unique avec un sélecteur Les deux / Horizontal / Vertical (arbitrage du 19/11) :
     chaque direction garde ses propres réglages ; « Les deux » applique seulement la propriété modifiée aux deux directions.
     Espacements proposés : ceux que PowerPoint reproduit nativement (arbitrage du 19/11) — graduations de l'axe pour les valeurs, les dates et
     les nombres ; une ligne toutes les N catégories pour un axe de catégories. Les réglages des axes ne sont jamais modifiés.
     Stockage par AXE (style.showGridlines, style.gridlines.value / .category) : « horizontal » et « vertical » suivent l'orientation réelle
     (barres horizontales : catégories à l'horizontale, valeurs à la verticale).
     ========================================================================== */
  var GRID_WIDTHS = [[0.5, 'Fine — 0,5 pt'], [0.75, 'Normale — 0,75 pt'], [1, 'Moyenne — 1 pt'], [1.5, 'Épaisse — 1,5 pt'], [2.25, 'Très épaisse — 2,25 pt']];
  var GRID_INTENSITIES = [['full', 'Normale'], ['medium', 'Atténuée'], ['light', 'Discrète']];
  var GRID_DASHES = [['solid', 'Continue', ''], ['dash', 'Tirets', '6 4'], ['dot', 'Points', '2 3']];
  var GRID_EVERY = [1, 2, 3, 4, 5, 6, 10, 12, 24];
  var GRID_DEFAULTS = { minor: false, color: null, widthPt: 0.75, dash: 'solid', intensity: 'full', every: 1 };
  var gridTarget = 'both';   // portée de l'apparence (état du menu, jamais enregistré)

  /** ctx : { element(), changeStyle(mutator(styleClone)) — une entrée Annuler par réglage —, close() } */
  function createGrid(ctx) {
    var node = h('div', 'dm-axesmenu dm-gridmenu'), focusKey = null;
    node.setAttribute('role', 'group'); node.setAttribute('aria-label', 'Quadrillage du graphique');
    var CH = function () { return DM.workspace.charts; };
    function key(k) { return 'dm-grid-' + k; }
    function toggle(k, label, on, onChange, disabled, tip) {
      var w = h('label', 'dm-axesmenu__check'), i = h('input'); i.type = 'checkbox'; i.checked = !!on; i.disabled = !!disabled; i.id = key(k); i.setAttribute('data-dm-grid', k);
      i.addEventListener('change', function () { focusKey = k; onChange(i.checked); });
      w.appendChild(i); w.appendChild(h('span', null, label)); if (tip) w.title = tip;
      return w;
    }
    function select(k, options, value, onChange, disabled, tip) {
      var s = h('select', 'dm-ui-select dm-axesmenu__ctl'); s.id = key(k); s.setAttribute('data-dm-grid', k); s.disabled = !!disabled;
      options.forEach(function (o) { var op = h('option', null, o[1]); op.value = String(o[0]); s.appendChild(op); });
      s.value = value === null || value === undefined ? '' : String(value);
      if (tip) s.title = tip;
      s.addEventListener('change', function () { focusKey = k; onChange(s.value); });
      return s;
    }
    function field(label, control, tip) { var f = h('div', 'dm-axesmenu__field'); f.appendChild(h('label', 'dm-axesmenu__label', label)); f.appendChild(control); if (tip) f.title = tip; return f; }
    function column(title, sub) { var c = h('section', 'dm-axesmenu__col'); c.appendChild(h('h4', 'dm-axesmenu__coltitle', title)); if (sub) c.appendChild(h('p', 'dm-axesmenu__hint', sub)); return c; }

    /** Orientation réelle et nature de l'axe des abscisses (catégories, dates natives ou nombres). */
    function geometry(e) {
      var type = e.content.chartType, ax = e.style.axisX || {}, kind = e.content.xKind;
      var timeAxis = type !== 'bar' && kind === 'date' && ax.timeScale === 'time';
      var cats = [];
      (e.content.series || []).forEach(function (s) { (s.cachedPoints || []).forEach(function (p) { if (cats.indexOf(p.x) === -1) cats.push(p.x); }); });
      var dateCat = !timeAxis && type !== 'scatter' && CH().dateCategoryAxis(e.content, ax, cats);   // dates en catégories : axe de dates pour PowerPoint
      var catAxis = type !== 'scatter' && !timeAxis && !dateCat;                                      // catégories TEXTE : une ligne toutes les N
      return { bar: type === 'bar', scatter: type === 'scatter', timeAxis: timeAxis, dateCat: dateCat, catAxis: catAxis, kind: kind,
               dirs: type === 'bar' ? { horizontal: 'category', vertical: 'value' } : { horizontal: 'value', vertical: 'category' } };
    }
    /** Échelle Y réellement dessinée (comme le moteur : séries de l'axe principal, zéro pour colonnes / aires / barres, intervalle principal). */
    function valueScale(e) {
      // P10-13 (D1) : échelle EFFECTIVE du moteur (empilement, fenêtre de dates, axes) — jamais un second calcul
      if (e.content.chartType === 'bar') return CH().barModel(e.content, e.content.series || [], e.style).sc;
      if (e.content.chartType !== 'scatter') { var RB = CH().rebased(e.content, e.style); return CH().xyModel(RB.content, RB.content.series || [], RB.style).sc; }   // base 100 : échelle dessinée
      var ay = e.style.axisY || {}, vals = [], zero = ['column', 'bar', 'area'].indexOf(e.content.chartType) !== -1;
      var stY = e.style.seriesStyles || {}, y2 = !!(e.style.axisY2 && typeof e.style.axisY2 === 'object');
      (e.content.series || []).forEach(function (s) {
        var ss = stY[s.seriesKey] || {};
        if (y2 && ss.axis === 'secondary') return;
        if (e.content.chartType !== 'bar' && ss.chartType && ss.chartType !== 'line') zero = true;
        (s.cachedPoints || []).forEach(function (p) { if (typeof p.y === 'number' && isFinite(p.y)) vals.push(p.y); });
      });
      if (e.content.chartType === 'scatter') zero = false;
      return CH().computeScale(vals.length ? vals : [0], zero, ay.min, ay.max, false, CH().yMajorStep(ay));
    }
    function cfg(e, role) { return CH().gridCfg(e.style, role); }
    /** Écrit une propriété du quadrillage pour un ou deux axes ; la valeur par défaut retire la clé (jamais de valeur contradictoire). */
    function setGrid(roles, prop, value) {
      ctx.changeStyle(function (st) {
        var g = st.gridlines && typeof st.gridlines === 'object' ? st.gridlines : {};
        roles.forEach(function (r) {
          var c = g[r] && typeof g[r] === 'object' ? g[r] : {};
          if (value === null || value === undefined || (prop !== 'show' && GRID_DEFAULTS[prop] === value) || (prop === 'show' && value === false)) delete c[prop];
          else c[prop] = value;
          if (Object.keys(c).length) g[r] = c; else delete g[r];
        });
        if (Object.keys(g).length) st.gridlines = g; else delete st.gridlines;
      });
    }
    function setShow(role, on) {
      if (role === 'value') ctx.changeStyle(function (st) { st.showGridlines = !!on; });
      else setGrid(['category'], 'show', !!on);
    }

    function direction(e, geo, dir) {
      var role = geo.dirs[dir], c = cfg(e, role), d = dir === 'horizontal' ? 'h' : 'v';
      var sub = role === 'value' ? 'Lignes de l’axe des valeurs (Y)' : geo.scatter ? 'Lignes de l’axe X (nombres)' : geo.timeAxis || geo.dateCat ? 'Lignes de l’axe X (dates)' : 'Lignes des catégories (axe X)';
      var col = column(dir === 'horizontal' ? 'Quadrillage horizontal' : 'Quadrillage vertical', sub);
      col.setAttribute('data-dm-grid-dir', dir); col.setAttribute('data-dm-grid-role', role);
      col.appendChild(toggle(d + '-show', 'Afficher', c.show, function (v) { setShow(role, v); }));
      // espacement : uniquement les configurations reproduites fidèlement par PowerPoint (arbitrage du 19/11)
      var ALIGNED = 'Aligné sur les graduations de l’axe (menu Axes) : seul espacement reproduit fidèlement dans PowerPoint.';
      if (role === 'category' && geo.catAxis) {
        var unit = geo.kind === 'date' ? ['observation', 'observations'] : ['catégorie', 'catégories'];
        var opts = GRID_EVERY.map(function (n) { return [n, n + ' ' + unit[n > 1 ? 1 : 0]]; });
        if (GRID_EVERY.indexOf(c.every) === -1) opts.push([c.every, c.every + ' ' + unit[1]]);
        col.appendChild(field('Une ligne toutes les', select(d + '-every', opts, c.every, function (v) { setGrid([role], 'every', Number(v)); }, !c.show,
          'Espacement propre au quadrillage : les libellés de l’axe ne changent pas.')));
      } else col.appendChild(field('Intervalle', select(d + '-every', [['axis', 'Graduations de l’axe']], 'axis', function () {}, true, ALIGNED), ALIGNED));
      // lignes intermédiaires : indépendantes des marques secondaires de l'axe ; proposées seulement si PowerPoint les place au même endroit
      var reason = null;
      if (role === 'value' && CH().valueGridMinor(valueScale(e), e.style.axisY || {}) === null) reason = 'Indisponible : fixez l’intervalle principal ou secondaire de l’axe Y (menu Axes) ; sinon PowerPoint choisirait un autre espacement.';
      if (role === 'category' && geo.timeAxis) reason = 'Indisponible : les lignes intermédiaires ne sont pas disponibles pour cette configuration temporelle afin de garantir la fidélité de l’export PowerPoint.';
      if (role === 'category' && geo.dateCat) reason = 'Indisponible pour un axe de dates par observation : PowerPoint trace une ligne à chaque date.';
      if (role === 'category' && geo.catAxis && c.every % 2 === 0) reason = 'Indisponible avec un nombre pair de catégories : PowerPoint ne trace de ligne intermédiaire qu’au centre d’une catégorie (1, 3, 5… catégories).';
      col.appendChild(toggle(d + '-minor', 'Lignes intermédiaires', c.minor, function (v) { setGrid([role], 'minor', v); }, !c.show || !!reason, reason || 'Lignes entre deux lignes principales (sans effet sur les marques de l’axe)'));
      if (reason && c.minor) { var p = h('p', 'dm-axesmenu__hint', 'Réglage conservé, non appliqué : ' + reason.replace(/^Indisponible : /, '')); p.setAttribute('data-dm-grid', d + '-minor-hint'); col.appendChild(p); }
      return col;
    }

    function appearance(e, geo) {
      var col = column('Apparence du quadrillage');
      var roles = gridTarget === 'both' ? ['value', 'category'] : [geo.dirs[gridTarget]];
      var same = function (prop) { var v = roles.map(function (r) { return cfg(e, r)[prop]; }); return v.every(function (x) { return x === v[0]; }) ? v[0] : undefined; };
      col.appendChild(field('Appliquer à', select('target', [['both', 'Les deux'], ['horizontal', 'Horizontal'], ['vertical', 'Vertical']], gridTarget,
        function (v) { gridTarget = v; focusKey = 'target'; refresh(); })));
      // type de ligne
      var dashRow = h('div', 'dm-gridmenu__dashes'), dash = same('dash');
      dashRow.setAttribute('role', 'group'); dashRow.setAttribute('aria-label', 'Type de ligne');
      GRID_DASHES.forEach(function (o) {
        var b = h('button', 'dm-gridmenu__dash'); b.type = 'button'; b.setAttribute('data-dm-grid', 'dash-' + o[0]); b.setAttribute('aria-pressed', String(dash === o[0])); b.title = o[1];
        b.innerHTML = '<svg viewBox="0 0 48 8" aria-hidden="true"><line x1="2" y1="4" x2="46" y2="4" stroke="currentColor" stroke-width="2"' + (o[2] ? ' stroke-dasharray="' + o[2] + '"' : '') + '/></svg>';
        b.appendChild(h('span', null, o[1]));
        b.addEventListener('click', function () { focusKey = 'dash-' + o[0]; setGrid(roles, 'dash', o[0]); });
        dashRow.appendChild(b);
      });
      col.appendChild(field('Type de ligne', dashRow));
      // couleurs : Auto (jeton du thème, color = null) ou palette Trame commune (P10 palettes unifiées : thème, nuances, standard, récentes,
      // Autres couleurs… HEX) ; code HEX direct conservé. Plus de pastilles propres au menu ni de sélecteur système.
      var P = DM.workspace.colorPalette, color = same('color'), sw = h('div', 'dm-gridmenu__swatches');
      sw.setAttribute('role', 'group'); sw.setAttribute('aria-label', 'Couleur des traits');
      var auto = h('button', 'dm-gridmenu__auto', 'Auto'); auto.type = 'button'; auto.setAttribute('data-dm-grid', 'color-auto'); auto.setAttribute('aria-pressed', String(color === null));
      auto.title = 'Couleur par défaut du quadrillage';
      auto.addEventListener('click', function () { focusKey = 'color-auto'; setGrid(roles, 'color', null); });
      sw.appendChild(auto);
      var trigger = h('button', 'dm-palette-trigger'); trigger.type = 'button'; trigger.setAttribute('data-dm-grid', 'color-palette'); trigger.setAttribute('aria-haspopup', 'dialog');
      trigger.style.background = color || 'transparent';
      trigger.title = color ? 'Couleur des traits — ' + color : color === null ? 'Couleur des traits — automatique' : 'Couleurs différentes';
      trigger.setAttribute('aria-label', 'Couleur des traits : palette Trame');
      trigger.addEventListener('click', function () {
        P.open({ anchor: trigger, container: node.closest('.dm-workspace-root') || document.body, family: 'line', title: 'Couleur du quadrillage',
          current: color === undefined ? 'mixed' : color, onPick: function (c) {
            if (!c) return;
            pickHex(c);
            var t = node.querySelector('[data-dm-grid="color-palette"]'); if (t) t.focus();   // le menu s'est redessiné : focus sur la nouvelle pastille
          } });
      });
      sw.appendChild(trigger);
      col.appendChild(field('Couleur', sw));
      var row = h('div', 'dm-axesmenu__row'), hex = h('input', 'dm-ui-input dm-axesmenu__ctl');
      hex.type = 'text'; hex.maxLength = 7; hex.placeholder = '#RRGGBB'; hex.id = key('color-hex'); hex.setAttribute('data-dm-grid', 'color-hex'); hex.setAttribute('aria-label', 'Couleur personnalisée : code HEX');
      hex.value = color || '';
      var pickHex = function (v) {
        var c = P && P.normalize ? P.normalize(v) : (/^#[0-9A-Fa-f]{6}$/.test(v) ? v.toUpperCase() : null);
        if (!c) { hint.textContent = 'Code attendu : # suivi de 6 chiffres hexadécimaux.'; return; }
        if (P && P.remember) P.remember('line', c);
        focusKey = null; setGrid(roles, 'color', c);
      };
      hex.addEventListener('change', function () { pickHex(hex.value.trim()); });
      row.appendChild(hex);
      var hint = h('p', 'dm-axesmenu__hint'); hint.setAttribute('role', 'alert'); hint.setAttribute('data-dm-grid', 'hint');
      col.appendChild(field('Couleur personnalisée', row));
      var wv = same('widthPt'), wopts = GRID_WIDTHS.slice();
      if (wv !== undefined && !wopts.some(function (o) { return o[0] === wv; })) wopts.push([wv, String(wv).replace('.', ',') + ' pt']);
      if (wv === undefined) wopts.unshift(['', 'Différentes']);
      var pair = h('div', 'dm-gridmenu__pair');   // épaisseur et intensité côte à côte : menu moins haut
      pair.appendChild(field('Épaisseur', select('width', wopts, wv === undefined ? '' : wv, function (v) { if (v !== '') setGrid(roles, 'widthPt', Number(v)); })));
      var iv = same('intensity'), iopts = GRID_INTENSITIES.slice();
      if (iv === undefined) iopts.unshift(['', 'Différentes']);
      pair.appendChild(field('Intensité', select('intensity', iopts, iv === undefined ? '' : iv, function (v) { if (v !== '') setGrid(roles, 'intensity', v); }),
        'Opacité des traits (la couleur enregistrée ne change pas)'));
      col.appendChild(pair);
      col.appendChild(hint);
      return col;
    }

    function refresh() {
      var e = ctx.element();
      node.textContent = '';
      if (!e || e.kind !== 'chart') { node.appendChild(h('p', 'dm-axesmenu__hint', 'Sélectionnez un graphique.')); return; }
      if (e.content.chartType === 'pie' || e.content.chartType === 'doughnut') { node.appendChild(h('p', 'dm-axesmenu__hint', 'Un camembert ou un anneau n’a pas de quadrillage.')); return; }
      var geo = geometry(e), body = h('div', 'dm-axesmenu__cols');
      body.appendChild(direction(e, geo, 'horizontal'));
      body.appendChild(direction(e, geo, 'vertical'));
      body.appendChild(appearance(e, geo));
      node.appendChild(body);
      var foot = h('div', 'dm-gridmenu__foot'), reset = h('button', 'dm-ui-btn dm-ui-btn--sm', 'Par défaut'), done = h('button', 'dm-ui-btn dm-ui-btn--sm dm-ui-btn--primary', 'Terminé');
      reset.type = done.type = 'button'; reset.setAttribute('data-dm-grid', 'reset'); done.setAttribute('data-dm-grid', 'done');
      reset.title = 'Rétablir le quadrillage par défaut (axes, séries et données inchangés)';
      reset.addEventListener('click', function () { focusKey = 'reset'; ctx.changeStyle(function (st) { st.showGridlines = true; delete st.gridlines; }); });
      done.addEventListener('click', function () { ctx.close(); });
      foot.appendChild(h('span', 'dm-axesmenu__hint', 'Modifications directes'));
      foot.appendChild(reset); foot.appendChild(done);
      node.appendChild(foot);
      if (focusKey) { var f = node.querySelector('[data-dm-grid="' + focusKey + '"]'); if (f && !f.disabled) f.focus(); }
    }
    refresh();
    return { node: node, refresh: refresh };
  }
  DM.workspace.gridMenu = Object.freeze({ create: createGrid });
})(window.DeckMaker = window.DeckMaker || {});
