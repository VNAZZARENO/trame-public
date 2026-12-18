/* ==========================================================================
   Trame — P11-10 : MENU « MISE EN FORME CONDITIONNELLE » (Accueil › Styles de tableau, à côté de Thèmes)
   Reprend l'organisation du POC V2 : menu des six règles + gestionnaire + effacements, éditeur par règle.
   Publie DM.workspace.cfMenu.create(ctx) → { node, refresh }.
   ctx : { element() → tableau courant, target() → { rowKey|null, columnKey|null }, save(rules) → bool, close() }.
   L'éditeur travaille sur une COPIE : Annuler ne modifie rien. Chaque validation = une modification (une entrée Annuler).
   ========================================================================== */
(function (DM) {
  'use strict';
  var CF = DM.conditionalFormat;
  var META = {
    sign: { title: 'Couleur selon le signe', desc: 'Positif vert · négatif rouge' },
    bars: { title: 'Barres de données', desc: 'Longueur proportionnelle à la valeur' },
    permanent: { title: 'Mise en évidence permanente', desc: 'Couleur liée à une ligne ou à une cellule' },
    threshold: { title: 'Règles de comparaison', desc: 'Seuils, égalité, intervalle' },
    rank: { title: 'Meilleures / moins bonnes valeurs', desc: 'Top N ou Bottom N, recalcul automatique' },
    heat: { title: 'Échelles de couleurs', desc: 'Dégradé automatique par colonne' }
  };
  var OP_LABELS = [['gt', 'Supérieur à'], ['gte', 'Supérieur ou égal à'], ['lt', 'Inférieur à'], ['lte', 'Inférieur ou égal à'], ['eq', 'Égal à'], ['neq', 'Différent de'], ['between', 'Compris entre (inclus)']];
  var OP_SIGN = { gt: '>', gte: '≥', lt: '<', lte: '≤', eq: '=', neq: '≠', between: 'entre' };
  // P12-19 : intitulés explicites des trois méthodes de mise en évidence permanente et description sous l'option choisie
  var MATCH_DESC = {
    row: 'La mise en forme suit la donnée sélectionnée grâce à son identifiant stable, même après un tri ou une actualisation.',
    text: 'La mise en forme s’applique à toutes les lignes contenant exactement le nom renseigné dans la colonne sélectionnée.',
    position: 'La mise en forme reste appliquée au numéro de ligne choisi, indépendamment de la donnée qui occupe cette position.',
    series: 'La mise en forme suit la série DataLoader de la colonne choisie, même après un tri ou une actualisation.'
  };
  var POSITION_HELP = 'La position est réévaluée après chaque tri, actualisation, insertion, suppression ou réorganisation de lignes. Si la ligne n’existe pas (tableau trop court), la règle reste enregistrée mais inactive. Elle l’emporte sur les mises en évidence par donnée ou par nom pour une même propriété ; les autres propriétés se cumulent. Elle ne modifie jamais les valeurs ni l’ordre des données.';
  var POSITION_ABSENT = 'Position absente (tableau trop court) : règle conservée, inactive';
  var STATUS = { 'missing-column': 'Colonne supprimée : règle inactive', 'missing-row': 'Donnée absente : règle inactive', ambiguous: 'Identifiant ambigu (plusieurs lignes) : règle suspendue',
    'incompatible-units': 'Unités incompatibles (pourcentage, devise ou nombre mélangés) : règle suspendue, réactivée dès que la colonne redevient homogène' };

  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = text; return n; }
  function letter(i) { var s = ''; i++; while (i > 0) { var m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); } return s; }
  function fmtNum(v) { return String(+v.toFixed(10)).replace('.', ',').replace('-', '−'); }
  function parseNum(x) {
    var s = String(x || '').trim().replace(/−/g, '-').replace(/[\s  ]/g, '').replace(/%$/, '').replace(',', '.');
    return /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(s) && isFinite(+s) ? +s : NaN;
  }
  function style(fill, color, bold) { return { fill: fill || null, color: color || null, bold: !!bold }; }

  function create(ctx) {
    var node = h('div', 'dm-cfmenu');
    node.setAttribute('role', 'dialog');
    node.setAttribute('aria-label', 'Mise en forme conditionnelle');
    var mode = 'menu', editing = null, confirm = null, P = DM.workspace && DM.workspace.colorPalette;

    function el() { return ctx.element(); }
    function rules() { return CF.rulesOf(el()); }
    function cols() { return el().content.columns.map(function (c) { return c.columnKey; }); }
    function headRow() {
      var e = el(), hr = e.content.sort && Array.isArray(e.content.sort.headerRows) && e.content.sort.headerRows[0];
      return e.content.rows.filter(function (r) { return r.rowKey === hr; })[0] || e.content.rows[0];
    }
    function colLabel(ck) {
      var i = cols().indexOf(ck);
      if (i < 0) return 'colonne supprimée';
      var hr = headRow(), v = hr && hr.cells[ck] ? hr.cells[ck].value : null;
      return letter(i) + (typeof v === 'string' && v.trim() ? ' · ' + v.trim() : '');
    }
    function labelCol() {   // colonne des libellés : la première colonne dont les lignes de données sont surtout du texte
      var e = el(), best = cols()[0];
      cols().some(function (ck) { var t = e.content.rows.filter(function (r) { return r.cells[ck] && typeof r.cells[ck].value === 'string' && r.cells[ck].value; }).length; if (t * 2 >= e.content.rows.length) { best = ck; return true; } return false; });
      return best;
    }
    function rowLabel(rk, refCk) {
      var e = el(), i = -1, row = null;
      e.content.rows.forEach(function (r, k) { if (r.rowKey === rk) { i = k; row = r; } });
      if (!row) return 'ligne supprimée';
      var v = row.cells[refCk || labelCol()] ? row.cells[refCk || labelCol()].value : null;
      return (v !== null && v !== undefined && v !== '' ? String(v) : 'Ligne ' + (i + 1)) + ' · ligne ' + (i + 1);
    }
    function target() {
      var t = ctx.target() || {}, e = el();
      var ck = cols().indexOf(t.columnKey) >= 0 ? t.columnKey : cols().filter(function (k) { return CF.stats(e, k).vals.length; })[0] || cols()[0];   // tableau entier : 1re colonne numérique
      return { rowKey: t.rowKey || null, columnKey: ck };
    }
    function targetText() {
      var t = target(), e = el();
      if (t.rowKey) { var i = e.content.rows.map(function (r) { return r.rowKey; }).indexOf(t.rowKey); return 'Cellule ' + letter(cols().indexOf(t.columnKey)) + (i + 1) + ' · ' + rowLabel(t.rowKey).split(' · ')[0]; }
      return 'Colonne ' + colLabel(t.columnKey);
    }
    function save(list, next) {
      if (!ctx.save(list)) return false;
      if (next) mode = next;
      render();
      return true;
    }

    /* --- en-tête et cible ------------------------------------------------------------------------- */
    function header(title) {
      var hd = h('div', 'dm-cfmenu__head');
      hd.appendChild(h('strong', null, title));
      var x = h('button', 'dm-ui-btn dm-ui-btn--ghost dm-ui-btn--sm dm-cfmenu__close', '×');
      x.type = 'button'; x.setAttribute('aria-label', 'Fermer'); x.title = 'Fermer';
      x.addEventListener('click', function () { ctx.close(); });
      hd.appendChild(x);
      node.appendChild(hd);
      var tg = h('div', 'dm-cfmenu__target', targetText());
      tg.setAttribute('data-dm-cf-target', '');
      node.appendChild(tg);
    }
    function preview(type) {
      var p = h('span', 'dm-cfmenu__preview dm-cfmenu__preview--' + type);
      if (type === 'sign') { p.appendChild(h('span', 'dm-cfmenu__p', '+2,45 %')); p.appendChild(h('span', 'dm-cfmenu__n', '−1,32 %')); }
      else if (type === 'bars') { ['g', 'r'].forEach(function (k) { var s = h('span', 'dm-cfmenu__sample'); s.appendChild(h('i', 'dm-cfmenu__sample-' + k)); p.appendChild(s); }); }
      else if (type === 'threshold') p.appendChild(h('b', null, '< −5 %'));
      else if (type === 'rank') p.appendChild(h('b', null, '1 · 2 · 3'));
      return p;
    }

    /* --- menu ------------------------------------------------------------------------------------- */
    function menu() {
      header('Mise en forme conditionnelle');
      var list = h('div', 'dm-cfmenu__options');
      CF.TYPES.forEach(function (type) {
        var b = h('button', 'dm-cfmenu__rule');
        b.type = 'button'; b.setAttribute('data-dm-cf-type', type);
        b.appendChild(preview(type));
        var tx = h('span', 'dm-cfmenu__ruletext'); tx.appendChild(h('b', null, META[type].title)); tx.appendChild(h('small', null, META[type].desc));
        b.appendChild(tx); b.appendChild(h('span', 'dm-cfmenu__arrow', '›'));
        b.addEventListener('click', function () { editing = defaultRule(type); mode = 'editor'; render(); });
        list.appendChild(b);
      });
      node.appendChild(list);
      var foot = h('div', 'dm-cfmenu__foot'), all = rules(), ck = target().columnKey;
      var colRules = all.filter(function (r) { return columnRule(r, ck); });
      footBtn(foot, 'manage', 'Gérer les règles (' + all.length + ')', false, function () { mode = 'manage'; render(); });
      footBtn(foot, 'clear-column', confirm === 'column' ? 'Confirmer : effacer ' + colRules.length + ' règle(s) de cette colonne' : 'Effacer les règles de cette colonne', !colRules.length, function () {
        if (confirm !== 'column') { confirm = 'column'; render(); return; }
        confirm = null; save(all.filter(function (r) { return !columnRule(r, ck); }));
      }, 'Les règles de ligne entière sont conservées');
      footBtn(foot, 'clear-all', confirm === 'all' ? 'Confirmer : effacer les ' + all.length + ' règle(s) du tableau' : 'Effacer toutes les règles du tableau', !all.length, function () {
        if (confirm !== 'all') { confirm = 'all'; render(); return; }
        confirm = null; save([]);
      }, 'Annulation possible (Ctrl+Z)');
      node.appendChild(foot);
    }
    function footBtn(foot, key, label, disabled, run, tip) {
      var b = h('button', 'dm-cfmenu__clear' + (confirm && key.indexOf('clear') === 0 && label.indexOf('Confirmer') === 0 ? ' dm-cfmenu__clear--confirm' : ''), label);
      b.type = 'button'; b.disabled = !!disabled; b.setAttribute('data-dm-cf-action', key);
      if (tip) b.title = tip;
      b.addEventListener('click', run);
      foot.appendChild(b);
    }
    /** Règle limitée à une colonne (POC : columnRule) : une règle de ligne entière n'en fait pas partie. */
    function columnRule(r, ck) { return r.type === 'permanent' ? r.scope === 'cell' && r.columnKey === ck : r.columnKey === ck && r.scope !== 'row'; }
    function defaultRule(type) {
      var t = target(), e = el(), ck = t.columnKey, unit = CF.columnUnit(e, ck);
      var common = { id: null, type: type, enabled: true, columnKey: ck };
      if (type === 'sign') return Object.assign(common, { positive: '#167337', negative: '#BC1D2B', bold: true });
      if (type === 'bars') return Object.assign(common, { positive: '#83CFA1', negative: '#EE929A' });
      if (type === 'permanent') {
        var rk = t.rowKey || (e.content.rows[1] || e.content.rows[0]).rowKey;
        return { id: null, type: type, enabled: true, match: 'row', rowKey: rk, scope: 'row', columnKey: null, style: style('#E8AD29', null, false) };
      }
      if (type === 'threshold') return Object.assign(common, { op: 'lt', a: unit === 'pct' ? -2 : 0, b: null, unit: unit, scope: 'cell', style: style('#F7BFC4', null, false) });
      if (type === 'rank') return Object.assign(common, { dir: 'top', n: 3, ties: true, scope: 'cell', style: style('#B8E3C4', null, false) });
      return Object.assign(common, { three: true, low: '#E99797', mid: '#FFF4D7', high: '#8BC99A' });
    }

    /* --- champs ----------------------------------------------------------------------------------- */
    function field(box, label, control, key) {
      var f = h('label', 'dm-cfmenu__field');
      if (key) f.setAttribute('data-dm-cf-field', key);
      f.appendChild(h('span', 'dm-cfmenu__label', label));
      f.appendChild(control);
      box.appendChild(f);
      return f;
    }
    function select(key, options, value, onChange) {
      var s = h('select', 'dm-ui-select dm-cfmenu__ctl');
      s.setAttribute('data-dm-cf', key);
      options.forEach(function (o) { var op = h('option', null, o[1]); op.value = String(o[0]); if (String(o[0]) === String(value)) op.selected = true; s.appendChild(op); });
      s.addEventListener('change', function () { onChange(s.value); });
      return s;
    }
    function input(key, value, onInput) {
      var i = h('input', 'dm-ui-input dm-cfmenu__ctl');
      i.type = 'text'; i.inputMode = 'decimal'; i.value = value; i.setAttribute('data-dm-cf', key);
      i.addEventListener('input', function () { onInput(i.value); });
      return i;
    }
    function check(box, key, label, value, onChange) {
      var l = h('label', 'dm-cfmenu__check'), c = h('input');
      c.type = 'checkbox'; c.checked = !!value; c.setAttribute('data-dm-cf', key);
      c.addEventListener('change', function () { onChange(c.checked); });
      l.appendChild(c); l.appendChild(document.createTextNode(label));
      box.appendChild(l);
      return c;
    }
    function color(box, key, label, value, onPick, family) {
      var b = h('button', 'dm-ui-btn dm-ui-btn--sm dm-cfmenu__color');
      b.type = 'button'; b.setAttribute('data-dm-cf', key); b.setAttribute('data-color', value || '');
      var sw = h('i', 'dm-cfmenu__swatch'); sw.style.background = value || 'transparent';
      b.appendChild(sw); b.appendChild(document.createTextNode(label));
      b.title = label + ' — ' + (value || 'aucune');
      b.setAttribute('aria-label', label + ' : ' + (value || 'aucune') + ' (palette Trame)');
      b.addEventListener('click', function () {
        if (!P) return;
        P.open({ anchor: b, container: node.closest('.dm-workspace-root') || document.body, family: family || 'fill', title: label, current: value || null,
          onPick: function (c) { if (!c) return; value = c; sw.style.background = c; b.setAttribute('data-color', c); b.title = label + ' — ' + c; onPick(c); } });
      });
      box.appendChild(b);
      return b;
    }
    function styleFields(box, r) {
      var s = r.style, grid = h('div', 'dm-cfmenu__two');
      var f1 = h('div'), f2 = h('div');
      check(f1, 'fillOn', 'Fond', s.fill !== null, function (v) { s.fill = v ? (s._fill || '#E8AD29') : null; });
      color(f1, 'fill', 'Couleur', s.fill || s._fill || '#E8AD29', function (c) { s._fill = c; if (s.fill !== null) s.fill = c; else { s.fill = c; f1.querySelector('[data-dm-cf="fillOn"]').checked = true; } });
      check(f2, 'textOn', 'Texte', s.color !== null, function (v) { s.color = v ? (s._color || '#172438') : null; });
      color(f2, 'textColor', 'Couleur', s.color || s._color || '#172438', function (c) { s._color = c; s.color = c; f2.querySelector('[data-dm-cf="textOn"]').checked = true; }, 'text');
      grid.appendChild(f1); grid.appendChild(f2);
      var blk = h('div', 'dm-cfmenu__block'); blk.appendChild(h('span', 'dm-cfmenu__label', 'Mise en forme')); blk.appendChild(grid);
      check(blk, 'bold', 'Gras', s.bold, function (v) { s.bold = v; });
      box.appendChild(blk);
    }
    function scopeField(box, r, cellLabel) {
      field(box, 'Appliquer à', select('scope', r.type === 'permanent' ? [['row', 'Ligne entière'], ['cell', 'Cellule identifiée']] : [['cell', 'Cellule de la colonne'], ['row', 'Ligne entière']], r.scope,
        function (v) { r.scope = v; if (r.type === 'permanent') { if (v === 'cell' && !r.columnKey) r.columnKey = target().columnKey; if (v === 'row') r.columnKey = null; render(); } }), 'scope');
      if (r.type === 'permanent' && r.scope === 'cell') field(box, cellLabel, select('targetCol', cols().map(function (k) { return [k, colLabel(k)]; }), r.columnKey, function (v) { r.columnKey = v; }), 'targetCol');
    }
    function colOptions(r) {
      var o = cols().map(function (k) { return [k, colLabel(k)]; });
      if (r.columnKey === null) o.unshift(['', '— colonne supprimée : à choisir —']);
      return o;
    }
    function help(box, text) { box.appendChild(h('p', 'dm-cfmenu__help', text)); }

    /* --- éditeur ---------------------------------------------------------------------------------- */
    function editor() {
      var r = editing;
      header((r.id ? 'Modifier · ' : 'Nouvelle règle · ') + META[r.type].title);
      var box = h('div', 'dm-cfmenu__editor'), e = el();
      if (r.type !== 'permanent') field(box, 'Colonne de référence', select('ruleCol', colOptions(r), r.columnKey === null ? '' : r.columnKey, function (v) {
        r.columnKey = v || null;
        if (r.type === 'threshold' && v) { var u = CF.columnUnit(el(), v); if (u !== r.unit) { r.unit = u; render(); } }
      }), 'ruleCol');
      if (r.type === 'sign' || r.type === 'bars') {
        var two = h('div', 'dm-cfmenu__two');
        color(two, 'pos', 'Positif', r.positive, function (c) { r.positive = c; }, r.type === 'sign' ? 'text' : 'fill');
        color(two, 'neg', 'Négatif', r.negative, function (c) { r.negative = c; }, r.type === 'sign' ? 'text' : 'fill');
        box.appendChild(two);
        if (r.type === 'sign') { check(box, 'bold', 'Valeurs non nulles en gras', r.bold, function (v) { r.bold = v; }); help(box, 'Les valeurs nulles, vides, textes et erreurs gardent leur mise en forme de base. Le fond n’est jamais modifié.'); }
        else help(box, 'Échelle automatique par colonne : max absolu. Si signes mixtes, le zéro est centré et les deux côtés utilisent la même échelle.');
      } else if (r.type === 'permanent') {
        var hasSeries = (e.bindings || []).some(function (b) { return b && b.seriesId; });
        var matchOpts = [['row', 'Une donnée précise'], ['text', 'Un nom dans une colonne'], ['position', 'La position dans le tableau']];
        if (hasSeries || r.match === 'series') matchOpts.splice(1, 0, ['series', 'Série DataLoader d’une colonne']);
        field(box, 'Mettre en évidence', select('match', matchOpts, r.match, function (v) {
          var row = r.rowKey ? e.content.rows.filter(function (x) { return x.rowKey === r.rowKey; })[0] : null, ref = r.refColumnKey || labelCol();
          delete r.rowKey; delete r.seriesId; delete r.text; delete r.refColumnKey; delete r.position; delete r._position;
          r.match = v;
          if (v === 'position') {   // numéro proposé : rang de la ligne précédemment visée parmi les lignes de données, sinon 1
            var head = e.content.sort && Array.isArray(e.content.sort.headerRows) ? e.content.sort.headerRows : [];
            var data = e.content.rows.filter(function (x) { return head.indexOf(x.rowKey) === -1; });
            var at = row ? data.indexOf(row) : -1;
            r.position = at >= 0 ? at + 1 : 1;
          } else if (v === 'row') r.rowKey = (row || e.content.rows[0]).rowKey;
          else {
            r.refColumnKey = v === 'series' ? (seriesCols()[0] || ref) : ref;
            var src = row || e.content.rows[1] || e.content.rows[0], cell = src.cells[r.refColumnKey];
            if (v === 'text') r.text = cell && typeof cell.value === 'string' ? cell.value : '';
            else r.seriesId = CF.seriesOf(e, cell) || (seriesChoices(r.refColumnKey)[0] || [''])[0];
          }
          render();
        }), 'match');
        help(box, MATCH_DESC[r.match]);
        if (r.match === 'position') {
          var pin = input('position', r._position !== undefined ? r._position : String(r.position), function (v) { r._position = v; }); pin.inputMode = 'numeric';
          field(box, 'Numéro de ligne (1 = première ligne de données)', pin, 'position');
        } else if (r.match === 'row') {
          field(box, 'Donnée (ligne)', select('rowKey', e.content.rows.map(function (x) { return [x.rowKey, rowLabel(x.rowKey)]; }).concat(r.rowKey === null ? [['', '— ligne supprimée —']] : []), r.rowKey === null ? '' : r.rowKey,
            function (v) { r.rowKey = v || null; }), 'rowKey');
        } else {
          field(box, 'Colonne de référence', select('refCol', (r.refColumnKey === null ? [['', '— colonne supprimée : à choisir —']] : []).concat(cols().map(function (k) { return [k, colLabel(k)]; })), r.refColumnKey === null ? '' : r.refColumnKey,
            function (v) { r.refColumnKey = v || null; if (r.match === 'series' && v) r.seriesId = (seriesChoices(v)[0] || [r.seriesId])[0]; render(); }), 'refCol');
          if (r.match === 'text') field(box, 'Nom exact', input('text', r.text || '', function (v) { r.text = v; }), 'text');
          else {
            var ch = seriesChoices(r.refColumnKey);
            if (r.seriesId && !ch.some(function (c) { return c[0] === r.seriesId; })) ch.unshift([r.seriesId, r.seriesId + ' — absente du tableau']);
            field(box, 'Série', select('seriesId', ch.length ? ch : [['', 'Aucune cellule reliée au DataLoader dans cette colonne']], r.seriesId || '', function (v) { r.seriesId = v; }), 'seriesId');
          }
        }
        scopeField(box, r, 'Colonne de la cellule');
        styleFields(box, r);
        help(box, r.match === 'position' ? POSITION_HELP : 'La couleur suit la donnée (clé de ligne ou série DataLoader), pas sa position : tri, actualisation et insertion de lignes la conservent. Une donnée absente laisse la règle inactive, jamais transférée. Le nom exact est une alternative : tous les noms identiques correspondent.');
      } else if (r.type === 'threshold') {
        field(box, 'Condition', select('op', OP_LABELS, r.op, function (v) { r.op = v; if (v === 'between' && r.b === null) r.b = r.a; if (v !== 'between') r.b = null; render(); }), 'op');
        var unit = r.unit === 'pct' ? ' en %' : '';
        var th = h('div', 'dm-cfmenu__two');
        field(th, (r.op === 'between' ? 'Seuil bas' : 'Seuil') + unit, input('a', r._a !== undefined ? r._a : fmtNum(r.a), function (v) { r._a = v; }), 'a');
        if (r.op === 'between') field(th, 'Seuil haut' + unit, input('b', r._b !== undefined ? r._b : fmtNum(r.b === null ? r.a : r.b), function (v) { r._b = v; }), 'b');
        box.appendChild(th);
        scopeField(box, r);
        styleFields(box, r);
        help(box, r.unit === 'pct' ? 'Saisir 2 pour 2 %, −2 pour −2 % (points de pourcentage, quelle que soit la convention de stockage). Comparaison sur la valeur réelle, jamais sur l’affichage arrondi.'
          : 'Seuil dans l’unité des valeurs de la colonne (montant, nombre), sans conversion. Comparaison sur la valeur réelle, jamais sur l’affichage arrondi.');
      } else if (r.type === 'rank') {
        var rk2 = h('div', 'dm-cfmenu__two');
        field(rk2, 'Classement', select('dir', [['top', 'Meilleures valeurs'], ['bottom', 'Moins bonnes valeurs']], r.dir, function (v) { r.dir = v; }), 'dir');
        var n = input('n', r._n !== undefined ? r._n : String(r.n), function (v) { r._n = v; }); n.inputMode = 'numeric';
        field(rk2, 'Nombre de valeurs', n, 'n');
        box.appendChild(rk2);
        check(box, 'ties', 'Inclure les ex æquo au seuil', r.ties, function (v) { r.ties = v; });
        scopeField(box, r);
        styleFields(box, r);
        help(box, 'Classement recalculé sur toute la colonne, indépendamment du tri d’affichage ; ex æquo exclus départagés par la clé de ligne.');
      } else if (r.type === 'heat') {
        field(box, 'Échelle', select('three', [['true', '3 couleurs'], ['false', '2 couleurs']], String(r.three), function (v) { r.three = v === 'true'; render(); }), 'three');
        var three = h('div', 'dm-cfmenu__three');
        color(three, 'low', 'Minimum', r.low, function (c) { r.low = c; });
        if (r.three) color(three, 'mid', 'Centre', r.mid, function (c) { r.mid = c; });
        color(three, 'high', 'Maximum', r.high, function (c) { r.high = c; });
        box.appendChild(three);
        help(box, 'En 3 couleurs : centre à zéro pour signes mixtes, sinon milieu min/max. Colonne constante : couleur centrale (ou minimum en 2 couleurs).');
      }
      var err = h('div', 'dm-cfmenu__error'); err.setAttribute('role', 'alert'); err.setAttribute('data-dm-cf-error', '');
      box.appendChild(err);
      var act = h('div', 'dm-cfmenu__actions');
      var cancel = h('button', 'dm-ui-btn dm-ui-btn--sm', 'Annuler'); cancel.type = 'button'; cancel.setAttribute('data-dm-cf-action', 'cancel');
      cancel.addEventListener('click', function () { mode = r.id ? 'manage' : 'menu'; editing = null; render(); });
      var ok = h('button', 'dm-ui-btn dm-ui-btn--sm dm-ui-btn--primary', r.id ? 'Enregistrer' : 'Appliquer'); ok.type = 'button'; ok.setAttribute('data-dm-cf-action', 'apply');
      ok.addEventListener('click', function () { var m = commitEditor(); if (m) err.textContent = m; });
      act.appendChild(cancel); act.appendChild(ok);
      box.appendChild(act);
      node.appendChild(box);
    }
    function seriesCols() { var e = el(); return cols().filter(function (ck) { return e.content.rows.some(function (x) { return CF.seriesOf(e, x.cells[ck]); }); }); }
    function seriesChoices(ck) {
      var e = el(), seen = Object.create(null), out = [];   // V146 (D7) : identifiants de série arbitraires
      e.content.rows.forEach(function (x) { var s = ck ? CF.seriesOf(e, x.cells[ck]) : null; if (s && !seen[s]) { seen[s] = true; out.push([s, rowLabel(x.rowKey) + ' · ' + s]); } });
      return out;
    }
    /** Validation de l'éditeur : message d'erreur ou null (règle enregistrée). */
    function commitEditor() {
      var r = CF.clone(editing);
      if (r.style) { delete r.style._fill; delete r.style._color; if (r.style.fill === null && r.style.color === null && !r.style.bold) return 'Choisir au moins une propriété de mise en forme (fond, texte ou gras).'; }
      if (r.type === 'threshold') {
        r.a = r._a !== undefined ? parseNum(r._a) : r.a;
        r.b = r.op === 'between' ? (r._b !== undefined ? parseNum(r._b) : r.b === null ? r.a : r.b) : null;
        delete r._a; delete r._b;
        if (!isFinite(r.a) || (r.op === 'between' && (!isFinite(r.b) || r.b < r.a))) return 'Saisir un seuil numérique ou un intervalle valide (seuil haut ≥ seuil bas).';
      }
      if (r.type === 'rank') {
        var n = r._n !== undefined ? Number(String(r._n).trim()) : r.n;
        delete r._n;
        if (!(Math.floor(n) === n && n >= 1 && n <= CF.MAX_N)) return 'Choisir un entier entre 1 et ' + CF.MAX_N + '.';
        r.n = n;
      }
      if (r.type === 'permanent' && r.match === 'position') {
        var pos = r._position !== undefined ? Number(String(r._position).trim()) : r.position;
        delete r._position;
        if (!(Number.isInteger(pos) && pos >= 1 && pos <= CF.MAX_POSITION)) return 'Choisir un numéro de ligne entier à partir de 1 (1 = première ligne de données, hors en-têtes).';
        r.position = pos;
      }
      if (r.columnKey === null && r.type !== 'permanent') return 'Choisir la colonne de référence.';
      if (r.type === 'permanent') {
        if (r.scope === 'cell' && !r.columnKey) return 'Choisir la colonne de la cellule.';
        if (r.match === 'row' && !r.rowKey) return 'Choisir la ligne à mettre en évidence.';
        if (r.match === 'text' && !(r.text || '').length) return 'Indiquer un nom exact.';
        if (r.match === 'series' && !r.seriesId) return 'Choisir une série DataLoader.';
        if (r.match !== 'row' && r.match !== 'position' && !r.refColumnKey) return 'Choisir la colonne de référence.';
      }
      var list = rules().slice();
      if (!r.id) { r.id = CF.nextId(list); list.push(r); }
      else { var i = list.map(function (x) { return x.id; }).indexOf(r.id); if (i < 0) return 'Règle introuvable (supprimée entre-temps).'; list[i] = r; }
      var errs = CF.validate(list);
      if (errs.length) return errs[0];
      editing = null;
      return save(list, 'manage') ? null : 'Modification refusée (voir le message).';
    }

    /* --- gestionnaire ----------------------------------------------------------------------------- */
    function describe(r) {
      if (r.type === 'permanent') {
        var who = r.match === 'row' ? (r.rowKey ? rowLabel(r.rowKey).split(' · ')[0] + ' · clé ' + r.rowKey : 'ligne supprimée')
          : r.match === 'series' ? 'série ' + r.seriesId + ' (colonne ' + (r.refColumnKey ? colLabel(r.refColumnKey) : 'supprimée') + ')'
          : r.match === 'position' ? 'ligne n° ' + r.position + ' · position dans le tableau'
          : '« ' + r.text + ' » · nom exact (colonne ' + (r.refColumnKey ? colLabel(r.refColumnKey) : 'supprimée') + ')';
        return who + ' · ' + (r.scope === 'row' ? 'ligne entière' : 'cellule ' + (r.columnKey ? colLabel(r.columnKey) : '(colonne supprimée)'));
      }
      var c = r.columnKey ? colLabel(r.columnKey) : 'colonne supprimée', u = r.unit === 'pct' ? ' %' : '';
      if (r.type === 'threshold') return c + ' ' + OP_SIGN[r.op] + ' ' + fmtNum(r.a) + u + (r.op === 'between' ? ' et ' + fmtNum(r.b) + u : '') + ' · ' + (r.scope === 'row' ? 'ligne entière' : 'cellule');
      if (r.type === 'rank') return c + ' · ' + (r.dir === 'top' ? 'Top ' : 'Bottom ') + r.n + (r.ties ? ' · ex æquo inclus' : '') + ' · ' + (r.scope === 'row' ? 'ligne entière' : 'cellule');
      if (r.type === 'heat') return c + ' · ' + (r.three ? 3 : 2) + ' couleurs';
      return c + (r.type === 'sign' ? ' · zéro neutre' : ' · échelle auto');
    }
    function swatches(r) {
      var a = r.style ? [r.style.fill, r.style.color].filter(Boolean) : r.type === 'heat' ? [r.low].concat(r.three ? [r.mid] : [], [r.high]) : [r.positive, r.negative];
      var s = h('span', 'dm-cfmenu__swatches');
      a.forEach(function (c) { var i = h('i', 'dm-cfmenu__swatch'); i.style.background = c; s.appendChild(i); });
      return s;
    }
    function manager() {
      header('Gérer les règles');
      var box = h('div', 'dm-cfmenu__manager'), list = rules(), status = CF.resolve(el()).status;
      help(box, 'Priorité de haut en bas, par propriété : le premier fond ou la première couleur de texte applicable l’emporte. Les barres restent indépendantes.');
      if (!list.length) box.appendChild(h('div', 'dm-cfmenu__empty', 'Aucune règle configurée.'));
      list.forEach(function (r, i) {
        var card = h('div', 'dm-cfmenu__card' + (r.enabled ? '' : ' dm-cfmenu__card--off'));
        card.setAttribute('data-dm-cf-rule', r.id);
        var t = h('div', 'dm-cfmenu__cardtitle'), cb = h('input');
        cb.type = 'checkbox'; cb.checked = r.enabled; cb.setAttribute('data-dm-cf-action', 'toggle'); cb.setAttribute('aria-label', 'Activer la règle ' + (i + 1));
        cb.addEventListener('change', function () { var l = CF.clone(list); l[i].enabled = cb.checked; save(l); });
        t.appendChild(cb); t.appendChild(h('span', null, (i + 1) + '. ' + META[r.type].title));
        card.appendChild(t);
        var d = h('div', 'dm-cfmenu__desc'); d.appendChild(swatches(r)); d.appendChild(document.createTextNode(' ' + describe(r)));
        card.appendChild(d);
        var stMsg = r.type === 'permanent' && r.match === 'position' && status[r.id] === 'missing-row' ? POSITION_ABSENT : STATUS[status[r.id]];
        if (r.enabled && stMsg) { var w = h('div', 'dm-cfmenu__status', stMsg); w.setAttribute('data-dm-cf-status', status[r.id]); card.appendChild(w); }
        var act = h('div', 'dm-cfmenu__cardactions');
        [['up', '↑', 'Priorité supérieure', i === 0], ['down', '↓', 'Priorité inférieure', i === list.length - 1], ['edit', 'Modifier'], ['delete', 'Supprimer']].forEach(function (a) {
          var b = h('button', 'dm-ui-btn dm-ui-btn--sm' + (a[0] === 'delete' ? ' dm-cfmenu__danger' : ''), a[1]);
          b.type = 'button'; b.setAttribute('data-dm-cf-action', a[0]); b.disabled = !!a[3];
          if (a[2]) { b.title = a[2]; b.setAttribute('aria-label', a[2]); }
          b.addEventListener('click', function () {
            var l = CF.clone(list);
            if (a[0] === 'edit') { editing = CF.clone(r); mode = 'editor'; render(); return; }
            if (a[0] === 'delete') l.splice(i, 1);
            else { var j = i + (a[0] === 'up' ? -1 : 1), x = l[i]; l[i] = l[j]; l[j] = x; }
            save(l);
          });
          act.appendChild(b);
        });
        card.appendChild(act);
        box.appendChild(card);
      });
      var foot = h('div', 'dm-cfmenu__actions');
      var back = h('button', 'dm-ui-btn dm-ui-btn--sm', 'Retour'); back.type = 'button'; back.setAttribute('data-dm-cf-action', 'back');
      back.addEventListener('click', function () { mode = 'menu'; render(); });
      var add = h('button', 'dm-ui-btn dm-ui-btn--sm dm-ui-btn--primary', 'Ajouter une règle'); add.type = 'button'; add.setAttribute('data-dm-cf-action', 'add');
      add.addEventListener('click', function () { mode = 'menu'; render(); });
      foot.appendChild(back); foot.appendChild(add);
      box.appendChild(foot);
      node.appendChild(box);
    }

    function render() {
      var e = el(), hadFocus = node.contains(document.activeElement);
      node.textContent = '';
      if (hadFocus || (node.isConnected && (!document.activeElement || document.activeElement === document.body))) {
        setTimeout(function () {   // focus gardé dans le menu redessiné (Échap, Tab, clavier)
          if (node.contains(document.activeElement)) return;
          var f = node.querySelector('.dm-cfmenu__rule, [data-dm-cf], [data-dm-cf-action]:not(:disabled)');
          if (f) f.focus({ preventScroll: true });
        }, 0);
      }
      if (!e || e.kind !== 'table') { node.appendChild(h('p', 'dm-cfmenu__help', 'Sélectionnez un tableau.')); return; }
      node.classList.toggle('dm-cfmenu--wide', mode !== 'menu');
      node.setAttribute('data-dm-cf-mode', mode);
      if (mode === 'editor' && editing) editor();
      else if (mode === 'manage') manager();
      else { mode = 'menu'; menu(); }
      if (mode !== 'menu' || !confirm) confirm = mode === 'menu' ? confirm : null;
    }
    render();
    return { node: node, refresh: render, mode: function () { return mode; } };
  }

  DM.workspace = DM.workspace || {};
  DM.workspace.cfMenu = Object.freeze({ create: create, META: META });
})(window.DeckMaker = window.DeckMaker || {});
