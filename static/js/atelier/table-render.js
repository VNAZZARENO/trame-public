/* =============================================================================
   DECK MAKER — RENDU DES TABLEAUX poc-2 (TASK 07, Agent 2)
   -----------------------------------------------------------------------------
   Fichier  : static/js/atelier/table-render.js
   Rôle     : fonction PURE de rendu d'un tableau (contrat POC2_CONTRAT_COMMUN.md v1.2, § 6) :
              styles de cellule, de ligne et d'en-tête, bordures du tableau et par côté, fusions.
   Publie   : DeckMaker.workspace.tables.render(body, element, helpers)
   Appelé   : par workspace-render.js (renderTable délègue ici).

   Priorité (§ 6.3) : cellule > ligne > colonne (columnStyles) > tableau ; null ou absent = hérite.
   Sans style.border ni style par cellule, le rendu est celui de poc-1 (règles de workspace.css).
   Les attributs data-dm-row / data-dm-col / data-dm-binding-id restent posés : l'édition
   des cellules sur la slide (Workspace) s'appuie dessus. Une cellule couverte par une
   fusion n'est pas dessinée.
   ========================================================================== */
(function (DM) {
  'use strict';

  var U = DM.utils;

  function el(tag, className, text) {
    var n = document.createElement(tag);
    if (className) n.className = className;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function pt(n) { return 'calc(var(--dm-workspace-scale, 1) * ' + n + 'px)'; }
  function fontStack(name) {
    return name ? '"' + String(name).replace(/["\\]/g, '') + '", Calibri, "Segoe UI", Arial, sans-serif' : 'var(--dm-font-family-slide)';
  }
  function obj(v) { return v && typeof v === 'object' && !Array.isArray(v) ? v : {}; }
  function first() {
    for (var i = 0; i < arguments.length; i++) if (arguments[i] !== null && arguments[i] !== undefined) return arguments[i];
    return undefined;
  }

  /** Dates calendaires ISO ou françaises complètes, ou horodatage ISO ; valeur source inchangée. */
  function tableDate(value) {
    if (typeof value !== 'string') return null;
    var french = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(value);
    if (french) value = french[3] + '-' + french[2].padStart(2, '0') + '-' + french[1].padStart(2, '0');
    var m = /^(\d{4})-(\d{2})-(\d{2})(?:$|T)/.exec(value);
    if (!m || +m[1] === 0) return null;
    var day = new Date(0);
    day.setUTCFullYear(+m[1], +m[2] - 1, +m[3]);
    if (day.getUTCFullYear() !== +m[1] || day.getUTCMonth() !== +m[2] - 1 || day.getUTCDate() !== +m[3]) return null;
    if (value.length > 10 && isNaN(new Date(value).getTime())) return null;
    return U.formatDate(value, { withTime: false });
  }

  /* Épaisseur au pixel le PLUS PROCHE : sans round(), le navigateur tronque (3 pt à l'échelle 1,25 = 3,74 px → 3 px, et
     0,5 / 1 / 2 / 3 pt devenaient 1 / 1 / 2 / 3 px). Valeurs stockées inchangées ; navigateur sans round() : comme avant. */
  var ROUND_PX = typeof CSS !== 'undefined' && CSS.supports && CSS.supports('width', 'round(nearest, 1.5px, 1px)');
  /** Trait CSS d'un côté : null = aucun trait. */
  function line(widthPt, dash, color) {
    if (!(widthPt > 0)) return 'none';
    var w = ROUND_PX ? 'round(nearest, ' + pt(widthPt) + ', 1px)' : pt(widthPt);
    return 'max(1px, ' + w + ') ' + (dash || 'solid') + ' ' + color;
  }

  /**
   * Carte des fusions : origine "r|c" → {rowSpan, colSpan}, et cellules couvertes "r|c" → true.
   * Une fusion hors bornes ou qui chevauche est ignorée (le modèle validé n'en contient pas).
   */
  function mergeMap(content) {
    var rowIndex = {}, colIndex = {};
    content.rows.forEach(function (r, i) { rowIndex[r.rowKey] = i; });
    content.columns.forEach(function (c, i) { colIndex[c.columnKey] = i; });
    var origins = {}, covered = {};
    (Array.isArray(content.merges) ? content.merges : []).forEach(function (m) {
      var r0 = rowIndex[m.rowKey], c0 = colIndex[m.columnKey];
      if (r0 === undefined || c0 === undefined) return;
      var rs = Math.max(1, m.rowSpan | 0), cs = Math.max(1, m.colSpan | 0);
      if (r0 + rs > content.rows.length || c0 + cs > content.columns.length) return;
      for (var r = r0; r < r0 + rs; r++) {
        for (var c = c0; c < c0 + cs; c++) {
          if (r !== r0 || c !== c0) covered[r + '|' + c] = true;
        }
      }
      origins[r0 + '|' + c0] = { rowSpan: rs, colSpan: cs };
    });
    return { origins: origins, covered: covered };
  }

  /* --- TASK 10 : hauteurs des lignes (pt) ---------------------------------------------------------------------
     Ligne de texte = plus grande police × interligne 1,2 + filet 0,75 pt, plus les marges haute et basse (2 + 2 pt,
     workspace.css). Source unique : table-structure.js › naturalHeights s'en sert pour le cadre (T05.14). */
  var LINE = 1.2, RULE_PT = 0.75, PAD_PT = 4, PAD_X_PT = 7.2;   // PAD_X_PT : marges gauche et droite par défaut d'une cellule sans marges explicites (workspace.css) ; P11-07 : 7,2 pt = 0,1 po, marL/marR par défaut de PowerPoint (avant : 5 pt)
  /* --- P7-20 (comportement natif PowerPoint) : TOUTE cellule revient à la ligne quand son texte dépasse sa largeur ----
     Affichage seulement : la valeur n'est jamais modifiée. Règles CSS de la cellule (workspace.css) : pre-wrap (sauts de
     ligne saisis gardés), overflow-wrap anywhere (mot trop long coupé), comme PowerPoint. Le nombre de lignes est mesuré
     par le navigateur dans une largeur réduite d'1 pt par prudence (une ligne de trop plutôt qu'un texte coupé). L'ancienne
     clé cellStyle.wrap est HISTORIQUE : acceptée par le contrat, elle ne commande plus rien. */
  var measureBox = null, measureCache = Object.create(null), measureCount = 0, fontsWatched = false;
  /* P8-10 (D1, contre-audit) : largeur (pt) du caractère visible le plus large du texte (0 : aucun). overflow-wrap anywhere
     coupe ENTRE deux caractères, jamais dans un caractère : une cellule dont la largeur utile (moins 1 pt de prudence) est
     plus petite ne peut pas afficher son texte, quel que soit le nombre de lignes. Sans canvas : 0,54 em (repli de
     export_tableaux.nombre_lignes). Même règle à l'export : export_tableaux.glyphe_max. */
  var glyphCtx = null, glyphCache = Object.create(null), glyphCount = 0;
  function widestGlyphPt(text, look) {
    var chars = String(text || '').replace(/\s+/g, '');
    if (!chars) return 0;
    if (glyphCtx === null) { try { glyphCtx = (typeof document !== 'undefined' && document.createElement('canvas').getContext('2d')) || false; } catch (err) { glyphCtx = false; } }
    var family = look.family, v = /^var\((--[\w-]+)\)$/.exec(family);
    if (v) family = (typeof document !== 'undefined' && getComputedStyle(document.documentElement).getPropertyValue(v[1]).trim()) || 'Calibri, sans-serif';   // police de la slide
    var font = (look.italic ? 'italic ' : '') + (look.bold ? '700 ' : '400 ') + '100px ' + family, key = font + '\u0000' + chars;
    if (glyphCache[key] === undefined) {
      var best = 0, seen = Object.create(null), ctx = glyphCtx;
      if (ctx) { ctx.font = '10px serif'; ctx.font = font; if (ctx.font.indexOf('100px') === -1) ctx = false; }   // police refusée par le canvas : repli
      Array.from(chars).forEach(function (ch) {
        if (seen[ch]) return;
        seen[ch] = true;
        best = Math.max(best, ctx ? ctx.measureText(ch).width / 100 : 0.54);
      });
      if (++glyphCount > 4000) { glyphCache = Object.create(null); glyphCount = 0; }
      if (typeof document === 'undefined' || !document.fonts || document.fonts.status === 'loaded') glyphCache[key] = best;   // police chargée seulement
      else return best * look.size;
    }
    return glyphCache[key] * look.size;
  }
  function wrappedLines(text, widthPt, look) {
    if (!text) return 1;
    var breaks = text.split('\n').length - 1;
    // chemin rapide : aucun glyphe ne dépasse 1 em ; une ligne sans saut qui tient en (longueur × taille) ne se renvoie pas
    if (!breaks && text.length * look.size <= widthPt - 1) return 1;
    if (typeof document === 'undefined' || !document.body) return 1 + breaks;
    var key = [widthPt, look.size, look.family, look.bold, look.italic, text].join('|');
    if (measureCache[key]) return measureCache[key];
    // polices en cours de chargement : mesure utilisée sans être mise en cache (elle pourrait être celle d'une police de
    // repli) ; à la fin d'un chargement, le cache est vidé
    var settled = !document.fonts || document.fonts.status === 'loaded';
    if (document.fonts && !fontsWatched) { fontsWatched = true; document.fonts.addEventListener('loadingdone', function () { measureCache = Object.create(null); measureCount = 0; }); }
    if (!measureBox) {
      measureBox = document.createElement('div');
      measureBox.setAttribute('aria-hidden', 'true');
      measureBox.style.cssText = 'position:absolute;left:-100000px;top:0;visibility:hidden;pointer-events:none;white-space:pre-wrap;' +
        'overflow-wrap:anywhere;line-height:1.2;padding:0;margin:0;border:0;font-variant-numeric:tabular-nums;';
    }
    if (!measureBox.isConnected) document.body.appendChild(measureBox);
    measureBox.style.width = Math.max(1, widthPt - 1) + 'pt';
    measureBox.style.fontSize = look.size + 'pt';
    measureBox.style.fontFamily = look.family;
    measureBox.style.fontWeight = look.bold ? '700' : '400';
    measureBox.style.fontStyle = look.italic ? 'italic' : 'normal';
    measureBox.textContent = text;
    var n = Math.max(1, Math.round(measureBox.getBoundingClientRect().height / (look.size * LINE * 4 / 3)));
    if (!settled) return n;
    if (++measureCount > 4000) { measureCache = Object.create(null); measureCount = 0; }
    return (measureCache[key] = n);
  }
  /* P7-20 (D1) : marges intérieures comme PowerPoint (marT, marR, marB, marL) : celles de la cellule (paddingPt), sinon
     celles du tableau (style.cellPaddingPt) ; null = modèle historique (2 / 5 pt de workspace.css, filet de 0,75 pt compté).
     Comme dans PowerPoint, les traits se posent DANS les marges : ils ne changent ni la hauteur ni la largeur utile. */
  function cellPadding(st, own) {
    var p = own && own.paddingPt && typeof own.paddingPt === 'object' ? own.paddingPt
      : st && st.cellPaddingPt && typeof st.cellPaddingPt === 'object' ? st.cellPaddingPt : null;
    return p ? { top: +p.top || 0, right: +p.right || 0, bottom: +p.bottom || 0, left: +p.left || 0 } : null;
  }
  /** Largeur de chaque colonne en pt, comme table-layout: fixed (ratios posés, le reste partagé à parts égales). */
  function columnWidthsPt(el) {
    var R = DM.workspace && DM.workspace.render, slideW = R && R.slideSize ? R.slideSize().widthPt : 960;
    var total = (el.layout && el.layout.width > 0 ? el.layout.width : 0) * slideW, cs = obj(obj(el.style).columnStyles);
    var ratios = el.content.columns.map(function (c) { var w = obj(cs[c.columnKey]).widthRatio; return typeof w === 'number' && w > 0 ? w : null; });
    var fixed = ratios.reduce(function (s, w) { return s + (w || 0); }, 0), free = ratios.filter(function (w) { return w === null; }).length;
    var scale = fixed > 1 || (!free && fixed > 0) ? 1 / fixed : 1, rest = free ? Math.max(0, 1 - fixed * scale) / free : 0;
    return ratios.map(function (w) { return total * (w === null ? rest : w * scale); });
  }
  /** Hauteur naturelle (pt) de chaque ligne : la plus grande police, puis le texte renvoyé à la ligne de chaque cellule
      (fusion horizontale : largeur des colonnes réunies ; fusion verticale : manque réparti entre ses lignes). */
  /* P8-10B : tableau plus petit que son contenu — après les marges verticales (TASK 10), les marges gauche et droite
     (facteur hx, 1 = entières) puis les polices (facteur k, chaque taille × k arrondie au dixième, jamais sous 2 pt)
     sont réduites À L'AFFICHAGE et à l'export : rien n'est écrit, les tailles choisies restent dans le modèle (un
     agrandissement les retrouve, sans dérive). Pas de 1/100 : calcul identique dans export_tableaux.py. */
  var FONT_MIN_PT = 2;
  function fitSize(size, k) { return k >= 1 ? size : Math.max(Math.min(FONT_MIN_PT, size), Math.round(size * k * 10) / 10); }
  function naturalHeights(el, padPt, hx, k) {
    var st = el.style || {}, cells = obj(st.cellStyles), rowSt = obj(st.rowStyles), colSt = obj(st.columnStyles);
    hx = typeof hx === 'number' ? hx : 1; k = typeof k === 'number' ? k : 1;
    var fs = st.fontSizePt || 11;   // taille enregistrée ; l'échelle k s'applique une seule fois (fitSize)
    var pad = typeof padPt === 'number' ? padPt : PAD_PT, kp = pad / PAD_PT, tp = cellPadding(st, null);
    // marges PowerPoint : compactées dans la même proportion que les marges historiques (k = 1 : marges entières)
    var line = function (sizes) { var m = Math.max.apply(null, sizes.concat([fs]).map(function (s) { return fitSize(s, k); })) * LINE; return tp ? m + kp * (tp.top + tp.bottom) : m + RULE_PT + pad; };
    var rows = {}, tall = [], mm = mergeMap(el.content), widths = columnWidthsPt(el), narrow = false, minWidthPt = 0;
    var total = widths.reduce(function (s, v) { return s + v; }, 0);
    el.content.rows.forEach(function (r, ri) {
      var h = line(el.content.columns.map(function (c) { return (obj(cells[r.rowKey])[c.columnKey] || {}).fontSizePt || fs; }));
      el.content.columns.forEach(function (c, ci) {
        if (mm.covered[ri + '|' + ci]) return;
        var own = obj(obj(cells[r.rowKey])[c.columnKey]);
        var span = mm.origins[ri + '|' + ci] || { rowSpan: 1, colSpan: 1 };
        var cp = cellPadding(st, own);
        var mar = cp ? hx * (cp.left + cp.right) : 2 * PAD_X_PT * hx, sw = 0;
        for (var x = ci; x < ci + span.colSpan; x++) sw += widths[x] || 0;
        var w = sw - mar;
        var size = fitSize(typeof own.fontSizePt === 'number' ? own.fontSizePt : fs, k);
        var text = cellText(r.cells[c.columnKey] || { value: null }, own.format || obj(colSt[c.columnKey]).format || { kind: 'text' }).text;
        var look = { size: size, family: fontStack(own.fontFamily || st.fontFamily), bold: first(own.bold, obj(rowSt[r.rowKey]).bold) === true, italic: own.italic === true };
        // P8-10 (D1) : une cellule trop étroite pour son plus large caractère ne « tient » jamais (auparavant : largeur < 4 pt
        // ignorée, donc acceptée). minWidthPt : largeur du tableau nécessaire, mêmes proportions de colonnes. Cellule sans
        // texte visible : aucune contrainte de largeur (tableaux et cellules vides).
        var g = widestGlyphPt(text, look);
        if (g > 0) {
          minWidthPt = Math.max(minWidthPt, sw > 0 ? (g + 1 + mar) * total / sw : Infinity);
          if (g > w - 1) { narrow = true; return; }
        } else if (w < 4) return;   // sans texte visible : pas de mesure (la ligne garde sa hauteur d'une ligne)
        var n = wrappedLines(text, w, look);
        if (n === 1 && span.rowSpan === 1 && !own.paddingPt) return;   // une ligne : déjà comptée par la police
        var need = n * size * LINE + (cp ? kp * (cp.top + cp.bottom) : RULE_PT + pad);
        if (span.rowSpan > 1) tall.push({ keys: el.content.rows.slice(ri, ri + span.rowSpan).map(function (x) { return x.rowKey; }), need: need });
        else h = Math.max(h, need);
      });
      rows[r.rowKey] = h;
    });
    // fusion verticale : si ses lignes réunies sont trop basses, le manque est réparti à parts égales entre elles
    // (les autres lignes ne changent pas ; une hauteur imposée reste un minimum)
    tall.forEach(function (t) {
      var have = t.keys.reduce(function (sum, k) { return sum + rows[k]; }, 0);
      if (t.need > have) t.keys.forEach(function (k) { rows[k] += (t.need - have) / t.keys.length; });
    });
    return { header: 0, rows: rows, narrow: narrow, minWidthPt: minWidthPt };   // P5 : plus de ligne d'en-tête (header gardé à 0)
  }
  /** Texte affiché d'une cellule (rendu et mesure du renvoi à la ligne) ; la valeur n'est jamais modifiée. */
  /* P7-20 (D3, contre-audit) : décimales d'un résultat, INDÉPENDANTES de sa grandeur. Précision machine = écriture la plus
     courte qui identifie la valeur stockée (String : 1000000000.123456, 10000000000000.12) : affichée en entier jusqu'à
     6 décimales (limite du contrat). Au-delà (0.30000000000000004, 1/3), arrondi à 6 décimales, zéros finaux retirés : aucun
     bruit binaire. Remplace une tolérance proportionnelle au montant, puis un arrondi à 15 chiffres significatifs, qui
     masquaient des décimales représentables. Même règle côté serveur : export_tableaux.decimales_auto. */
  function autoDecimals(v) {
    var m = /^-?\d+(?:\.(\d+))?(?:e([+-]\d+))?$/.exec(String(v));
    if (!m) return 0;
    var d = Math.max(0, (m[1] ? m[1].length : 0) - (m[2] ? +m[2] : 0));
    if (d <= 6) return d;
    var f = /\.(\d*?)0*$/.exec(v.toFixed(6));
    return f ? f[1].length : 0;
  }
  /* P7-20 (D3) : résultat de formule dans un format DÉDUIT (auto) : au moins les décimales du format, davantage si la valeur
     l'exige (6 au plus) ; un résultat qui change n'est jamais arrondi en silence. Saisie et format choisi : inchangés. */
  function displayFormat(cell, fmt) {
    var v = cell.value;
    if (!fmt || fmt.auto !== true || fmt.kind !== 'number' || !cell.formula || typeof v !== 'number' || !isFinite(v)) return fmt;
    var d = autoDecimals(v);
    if (d <= fmt.decimals) return fmt;
    var out = {}; Object.keys(fmt).forEach(function (k) { out[k] = fmt[k]; }); out.decimals = d;
    return out;
  }
  function cellText(cell, fmt) {
    fmt = displayFormat(cell, fmt);
    var missing = cell.value === null || cell.value === undefined;
    var dateText = fmt.kind === 'date' && !missing && cell.value !== '' ? tableDate(cell.value) : null;
    var invalidDate = fmt.kind === 'date' && !missing && cell.value !== '' && dateText === null;
    var text = cell.formula && cell.formula.error ? cell.formula.error : cell.formula && typeof cell.value==='boolean' ? (cell.value?'VRAI':'FAUX') : cell.value === '' ? ''
      : fmt.kind === 'date' && !missing ? (invalidDate ? String(cell.value) : dateText)
      : U.formatNumber(cell.value, fmt);
    return { text: text, missing: missing, invalidDate: invalidDate };
  }
  /**
   * Hauteur de chaque ligne du corps dans un cadre de framePt. Les lignes sans hauteur imposée se partagent l'espace
   * libre à parts égales, sans descendre sous leur texte : laissé au navigateur, il était réparti au prorata du contenu
   * (une ligne vide écrasée, qui grandissait à la première saisie ; une police plus grande qui réduisait les autres).
   * Texte plus haut que le cadre (tableaux importés) : marges haute et basse réduites jusqu'à 0, cadre inchangé ;
   * overflow = même sans marges, le texte ne tient pas.
   */
  function rowLayout(el, framePt) {
    var rs = obj(obj(el.style).rowStyles);
    var fit = function (pad, hx, k) {
      var nat = naturalHeights(el, pad, hx, k), fixed = 0, auto = [];
      el.content.rows.forEach(function (r) {
        var h = obj(rs[r.rowKey]).heightPt;
        if (typeof h === 'number') fixed += Math.max(h, nat.rows[r.rowKey]); else auto.push(r.rowKey);
      });
      // P8-10 (D1) : cellule trop étroite = besoin infini (marges horizontales puis polices réduites, sinon débordement)
      return { nat: nat, fixed: fixed, auto: auto, need: nat.narrow ? Infinity : auto.reduce(function (s, k) { return s + nat.rows[k]; }, nat.header + fixed) };
    };
    /* P12-22 (bug critique n° 1) : on ne compacte que ce qui libère de la place. Cible = le cadre, ou, s'il est inatteignable
       même au plus compact (hauteurs IMPOSÉES plus hautes que le cadre), ce besoin minimal : une police n'est plus réduite
       à 2 pt quand cette réduction ne raccourcit rien (avant : 0,01 pt de trop sur des lignes à hauteur imposée suffisait à
       afficher toutes les polices à 2 pt, ruban sans effet). Cadre atteignable ou cellule trop étroite : comportement inchangé.
       Même règle dans export_tableaux.py › ajustement. */
    var target = framePt;
    // P8-10B : plus grand facteur (en 1/100) dont le besoin tient dans la cible ; 0 (marges) ou 1/100 (polices) sinon
    var largest = function (lo, need) {
      var a = lo, b = 100;
      while (a < b) { var m = Math.ceil((a + b) / 2); if (need(m / 100) <= target) a = m; else b = m - 1; }
      return a / 100;
    };
    var pad = PAD_PT, hx = 1, k = 1, f = fit(pad), f0 = null;
    if (f.need > framePt) {
      var floor = fit(0, 0, 0.01).need;
      if (isFinite(floor) && floor > framePt) target = floor;
    }
    if (f.need > target) {
      // besoin convexe en fonction de la marge : l'interpolation entre 0 et 4 pt tient toujours dans le cadre
      f0 = fit(0);
      pad = f0.need >= target ? 0 : Math.floor(PAD_PT * (target - f0.need) / (f.need - f0.need) * 100) / 100;
      f = fit(pad);
      if (f0.need > target) {   // P8-10B : marges verticales à 0 insuffisantes → marges horizontales, puis polices
        if (fit(0, 0).need <= target) hx = largest(0, function (v) { return fit(0, v).need; });
        else { hx = 0; k = largest(1, function (v) { return fit(0, 0, v).need; }); }
        f = fit(0, hx, k);
        f0 = k > 0.01 ? fit(0, 0, 0.01) : f;   // le plus compact possible : minNeedPt
      }
    }
    var heights = {}, list = f.auto, free = framePt - f.nat.header - f.fixed, changed = true;
    while (changed && list.length) {
      var share = free / list.length;
      changed = false;
      list = list.filter(function (k) {
        if (f.nat.rows[k] <= share) return true;
        heights[k] = f.nat.rows[k];
        free -= f.nat.rows[k];
        changed = true;
        return false;
      });
    }
    list.forEach(function (k) { heights[k] = free / list.length; });
    // minNeedPt (P8-10A) : hauteur nécessaire au rendu le plus compact (message de refus d'un cadre trop petit)
    // narrow / minWidthPt (P8-10 D1) : même au plus compact, un caractère ne tient pas dans sa colonne ; largeur nécessaire
    var c0 = (f0 || f).nat;
    return { pad: pad, hx: hx, k: k, heights: heights, overflow: f.need > framePt + 0.5, minNeedPt: (f0 || f).need, narrow: !!c0.narrow, minWidthPt: c0.minWidthPt };
  }

  /** Style de texte et de fond d'une cellule (objet CellStyle, RowStyle ou rien). */
  function applyCellLook(node, cell, row, defaults) {
    var bg = first(cell.background, row.background, defaults.background);
    if (bg) node.style.background = bg;
    var color = first(cell.color, row.color, defaults.color);
    if (color) node.style.color = color;
    var bold = first(cell.bold, row.bold, defaults.bold);
    if (bold !== undefined) node.style.fontWeight = bold ? '700' : '400';
    if (cell.italic !== null && cell.italic !== undefined) node.style.fontStyle = cell.italic ? 'italic' : 'normal';
    if (cell.underline !== null && cell.underline !== undefined) node.style.textDecoration = cell.underline ? 'underline' : 'none';
    if (typeof cell.fontSizePt === 'number') node.style.fontSize = pt(cell.fontSizePt);
    if (typeof cell.fontFamily === 'string' && cell.fontFamily) node.style.fontFamily = fontStack(cell.fontFamily);   // contrat v1.3
    var align = first(cell.align, defaults.align);
    if (align) node.style.textAlign = align;
    if (cell.verticalAlign) node.style.verticalAlign = cell.verticalAlign;
  }

  /** P11-10 : fond, couleur, gras et barre de données conditionnels PAR-DESSUS le style de base (jamais enregistrés).
      keepColor : valeur absente ou erreur de formule, leur couleur de signalement est conservée (comme l'export). */
  function applyConditional(td, fx, keepColor) {
    td.setAttribute('data-dm-cf', '1');
    if (fx.fill) td.style.background = fx.fill;
    if (fx.color && !keepColor) td.style.color = fx.color;
    if (fx.bold) td.style.fontWeight = '700';
    if (!fx.bar) return;
    // Barre et ligne du zéro = IMAGES DE FOND de la cellule (dégradés à arrêts nets, comme l'export PowerPoint) : aucun
    // élément positionné (Chromium n'imprime plus les bordures fusionnées d'une cellule positionnée), texte au-dessus,
    // dimensions inchangées. Le fond (couleur) reste celui de la base ou de la règle prioritaire.
    var b = fx.bar, layers = [];
    if (b.zero !== null && b.zero !== undefined) {
      layers.push('linear-gradient(to right, transparent calc(' + b.zero + '% - 0.5px), rgba(100, 116, 139, 0.6) calc(' + b.zero + '% - 0.5px), rgba(100, 116, 139, 0.6) calc(' + b.zero + '% + 0.5px), transparent calc(' + b.zero + '% + 0.5px))');
    }
    if (b.width > 0) layers.push('linear-gradient(to right, transparent ' + b.left + '%, ' + b.color + ' ' + b.left + '%, ' + b.color + ' ' + (b.left + b.width) + '%, transparent ' + (b.left + b.width) + '%)');
    td.style.backgroundImage = layers.join(', ');
    td.style.backgroundRepeat = 'no-repeat';
    td.style.backgroundPosition = 'center';
    td.style.backgroundSize = '100% calc(100% - ' + pt(3) + ')';
    td.classList.add('dm-cf-cell');
    td.setAttribute('data-dm-cf-bar', [b.left, b.width, b.color || '', b.zero === null || b.zero === undefined ? '' : b.zero].join('|'));
  }

  var SIDES = ['top', 'right', 'bottom', 'left'];
  var FACING = { top: 'bottom', bottom: 'top', left: 'right', right: 'left' };

  /**
   * Bordures d'une cellule (grille logique : lignes 0..n, 0 = en-tête s'il est affiché).
   * table : style.border (ou null = règles CSS de poc-1) ; sides : borders de la cellule.
   * Renvoie, par côté, { css, own, inline } : own = trait posé sur la cellule (borders), sinon trait du tableau ;
   * inline = à écrire sur la cellule (sans style.border, seuls les traits posés le sont : le reste suit workspace.css).
   */
  function cellBorders(pos, table, sides, borderColor) {
    var out = {};
    if (table) {
      var w = typeof table.widthPt === 'number' ? table.widthPt : 0.75;
      var inner = table.inner || 'horizontal';
      var lastRow = pos.row + pos.rowSpan - 1 >= pos.rows - 1;
      var lastCol = pos.col + pos.colSpan - 1 >= pos.cols - 1;
      var tr = line(w, table.dash, borderColor);
      out.top = pos.row === 0 && table.outer ? tr : 'none';
      out.left = pos.col === 0 && table.outer ? tr : 'none';
      out.bottom = lastRow ? (table.outer ? tr : 'none') : (inner === 'none' ? 'none' : tr);
      out.right = lastCol ? (table.outer ? tr : 'none') : (inner === 'all' ? tr : 'none');
    } else {
      out = { top: 'none', right: 'none', bottom: poc1Line(borderColor), left: 'none' };   // workspace.css (poc-1)
    }
    var res = {};
    SIDES.forEach(function (side) {
      var s = obj(sides)[side];
      var own = !!(s && typeof s === 'object');   // null : hérite du tableau
      var stroke = own ? { widthPt: s.widthPt, dash: s.dash || 'solid', color: s.color || null }
        : out[side] !== 'none' ? { widthPt: table && typeof table.widthPt === 'number' ? table.widthPt : 0.75, dash: table && table.dash || 'solid', color: null } : null;
      res[side] = { css: own ? line(s.widthPt, s.dash, s.color || borderColor) : out[side], own: own, inline: own || !!table, stroke: stroke };
    });
    return res;
  }
  /* Trait de poc-1 posé par workspace.css sur le bas de chaque cellule (même expression, pour le recopier à l'identique). */
  function poc1Line(color) { return 'max(1px, ' + pt(0.75) + ') solid ' + color; }

  /**
   * TASK 07 (P13A) : en border-collapse, deux cellules voisines proposent chacune un trait pour leur arête commune et le
   * navigateur garde le plus épais, puis le continu, puis celui de la cellule du haut / de gauche. Un trait POSÉ sur une
   * cellule (borders) était ainsi masqué par le trait du TABLEAU de sa voisine (bordure posée à 0,5 ou 1 pt, en tirets,
   * ou « Aucune bordure » sans effet en haut / à gauche). Ici, sur une arête commune, le trait posé l'emporte toujours :
   * le trait du tableau de la voisine est retiré de cette arête (et rendu aux autres voisines d'une cellule fusionnée).
   * Deux traits posés sur la même arête : ils sont égaux quand ils viennent du ruban (setCellBorders écrit les deux côtés).
   */
  function resolveSharedEdges(items) {
    var at = {};
    items.forEach(function (it) {
      for (var r = it.pos.row; r < it.pos.row + it.pos.rowSpan; r++) {
        for (var c = it.pos.col; c < it.pos.col + it.pos.colSpan; c++) at[r + '|' + c] = it;
      }
    });
    function across(it, side) {
      var p = it.pos, out = [], seen = [];
      var cells = side === 'top' || side === 'bottom'
        ? range(p.col, p.colSpan).map(function (c) { return [side === 'top' ? p.row - 1 : p.row + p.rowSpan, c]; })
        : range(p.row, p.rowSpan).map(function (r) { return [r, side === 'left' ? p.col - 1 : p.col + p.colSpan]; });
      cells.forEach(function (rc) { var n = at[rc[0] + '|' + rc[1]]; if (n && seen.indexOf(n) === -1) { seen.push(n); out.push(n); } });
      return out;
    }
    items.forEach(function (it) {
      SIDES.forEach(function (side) {
        var b = it.borders[side];
        if (b.css === 'none') return;
        var others = across(it, side), face = FACING[side];
        var span = side === 'top' || side === 'bottom' ? 'colSpan' : 'rowSpan';
        // A shorter explicit edge can override part of a merged edge without
        // repainting the other cells along that merged edge.
        var partial = b.own && others.some(function (n) { return n.borders[face].own && n.pos[span] < it.pos[span]; });
        if (b.own && !partial || !others.some(function (n) { return n.borders[face].own; })) return;
        var tableLine = b.css;
        var tableStroke = b.stroke;
        it.borders[side] = { css: 'none', own: false, inline: true, stroke: null };
        others.forEach(function (n) {   // voisines sans trait posé : elles gardent le trait du tableau sur leur part de l'arête
          var f = n.borders[face];
          if (!f.own && (partial || f.css === 'none')) n.borders[face] = { css: tableLine, own: false, inline: true, stroke: tableStroke };
        });
      });
    });
  }
  /* P7-20 (D1) : demi-épaisseur de chaque arête d'une cellule à marges PowerPoint : trait le plus épais des deux cellules
     qui la partagent (règle de border-collapse). Elle est retirée de la marge, pour que les traits ne changent ni la
     hauteur des lignes ni la largeur utile, comme dans PowerPoint. */
  function edgeHalves(items) {
    var at = {}, w = function (b) { return b && b.stroke && b.css !== 'none' ? b.stroke.widthPt : 0; };
    items.forEach(function (it) {
      for (var r = it.pos.row; r < it.pos.row + it.pos.rowSpan; r++) for (var c = it.pos.col; c < it.pos.col + it.pos.colSpan; c++) at[r + '|' + c] = it;
    });
    items.forEach(function (it) {
      if (!it.pad) return;
      var p = it.pos;
      it.half = {};
      SIDES.forEach(function (side) {
        if (it.vOnly && (side === 'left' || side === 'right')) return;   // P11-12 : marges historiques, seules les marges haute et basse absorbent le trait
        var max = w(it.borders[side]);
        var cells = side === 'top' || side === 'bottom'
          ? range(p.col, p.colSpan).map(function (c) { return [side === 'top' ? p.row - 1 : p.row + p.rowSpan, c]; })
          : range(p.row, p.rowSpan).map(function (r) { return [r, side === 'left' ? p.col - 1 : p.col + p.colSpan]; });
        cells.forEach(function (rc) { var n = at[rc[0] + '|' + rc[1]]; if (n) max = Math.max(max, w(n.borders[FACING[side]])); });
        // P11-12 : demi-trait de l'arête retiré de la marge (aussi sans marges PowerPoint, côtés haut et bas) : la hauteur d'une ligne
        // sans hauteur imposée vient alors de tr.style.height (modèle) et plus de l'épaisseur des traits.
        it.half[side] = max / 2;
      });
    });
  }
  function range(start, count) { var out = []; for (var i = 0; i < count; i++) out.push(start + i); return out; }

  // Pure border geometry shared by rendering and immediate ribbon edits.
  function borderCells(element) {
    var c = element.content, st = element.style || {}, mm = mergeMap(c), items = [];
    c.rows.forEach(function (r, ri) { c.columns.forEach(function (col, ci) {
      if (mm.covered[ri + '|' + ci]) return;
      var span = mm.origins[ri + '|' + ci] || { rowSpan: 1, colSpan: 1 };
      var pos = { row: ri, col: ci, rowSpan: span.rowSpan, colSpan: span.colSpan, rows: c.rows.length, cols: c.columns.length };
      var own = obj(obj(obj(st.cellStyles)[r.rowKey])[col.columnKey]);
      items.push({ ref: { row: r.rowKey, col: col.columnKey }, pos: pos,
        borders: cellBorders(pos, st.border || null, own.borders, st.borderColor || '#000000') });
    }); });
    resolveSharedEdges(items);
    return items;
  }
  function frameBorderInsetPt(element) {
    var top = 0, bottom = 0;
    borderCells(element).forEach(function (it) {
      if (it.pos.row === 0 && it.borders.top.stroke) top = Math.max(top, it.borders.top.stroke.widthPt);
      if (it.pos.row + it.pos.rowSpan === it.pos.rows && it.borders.bottom.stroke) bottom = Math.max(bottom, it.borders.bottom.stroke.widthPt);
    });
    return (top + bottom) / 2;
  }

  function applyBorders(it) {
    SIDES.forEach(function (side) {
      var b = it.borders[side], Side = side.charAt(0).toUpperCase() + side.slice(1);
      if (b.inline) it.node.style['border' + Side] = b.css;
      if (it.vOnly && (side === 'left' || side === 'right')) return;
      // P7-20 (D1) : marge PowerPoint, demi-trait de l'arête retiré (le trait se pose dans la marge, comme dans PowerPoint)
      if (it.pad) it.node.style['padding' + Side] = pt(Math.max(0, it.pad[side] - (it.half ? it.half[side] : 0)));
    });
  }

  /**
   * @param {HTMLElement} body  .dm-workspace-el__body
   * @param {Element} element   kind 'table'
   */
  function render(body, element) {
    var st = element.style || {};
    var content = element.content || { columns: [], rows: [] };
    var colStyles = obj(st.columnStyles);
    var rowStyles = obj(st.rowStyles);
    var cellStyles = obj(st.cellStyles);
    var border = st.border && typeof st.border === 'object' ? st.border : null;
    var borderColor = st.borderColor || 'var(--dm-workspace-table-border, var(--dm-table-border))';
    // P5 (option B) : plus de ligne d'en-tête ni de bandes automatiques. Un ancien tableau est migré à la
    // lecture (contrats.js › migrateTableHeader) ; showHeader, header*, zebra ne sont plus lus ici.
    var merges = mergeMap(content);
    // P11-10 : mise en forme conditionnelle résolue UNE fois par rendu (conditional-format.js, même moteur que l'export)
    var cfCells = DM.conditionalFormat && Array.isArray(st.conditionalRules) && st.conditionalRules.length ? DM.conditionalFormat.resolve(element).cells : {};
    var cellsBorders = [];   // bordures résolues après coup, quand toutes les cellules sont connues
    var nCols = content.columns.length;
    var nRows = content.rows.length;
    // TASK 10 : hauteur du cadre en pt (format de la slide du projet) → hauteurs des lignes et marges
    var R = DM.workspace && DM.workspace.render, slideH = R && R.slideSize ? R.slideSize().heightPt : 540;
    var fit = element.layout && element.layout.height > 0 ? rowLayout(element, Math.max(0, element.layout.height * slideH - frameBorderInsetPt(element))) : null;
    var compact = fit && fit.pad < PAD_PT ? pt(fit.pad / 2) : null;
    var hx = fit ? fit.hx : 1, kf = fit ? fit.k : 1;   // P8-10B : marges gauche/droite et polices ajustées à l'affichage
    if (fit && fit.overflow) {
      body.classList.add('dm-workspace-table-host--overflow');
      body.title = 'Texte du tableau plus haut que son cadre : agrandissez le cadre pour tout afficher.';
    } else if (kf < 1) {
      body.title = 'Police réduite à l\'affichage (' + Math.round(kf * 100) + ' %, 2 pt au moins) pour tenir dans le cadre ; ' +
        'les tailles choisies restent enregistrées et reviennent quand le cadre est agrandi.';
    }

    var table = el('table', 'dm-workspace-table');
    table.style.fontFamily = fontStack(st.fontFamily);
    table.style.fontSize = pt(fitSize(st.fontSizePt || 11, kf));
    table.style.color = st.bodyColor || '#101828';
    if (st.borderColor) table.style.setProperty('--dm-workspace-table-border', st.borderColor);
    if (border) table.classList.add('dm-workspace-table--bordered');

    var widths = content.columns.map(function (c) {
      var cs = colStyles[c.columnKey];
      return cs && typeof cs.widthRatio === 'number' ? cs.widthRatio : null;
    });
    // Keep one col per logical column, including automatic widths. Besides
    // merged cells this exposes the browser's actual column dimensions.
    {
      var cg = el('colgroup');
      widths.forEach(function (w) {
        var col = el('col');
        if (w !== null) col.style.width = (w * 100) + '%';
        cg.appendChild(col);
      });
      table.appendChild(cg);
    }

    var tbody = el('tbody');
    var offset = 0;
    content.rows.forEach(function (row, i) {
      var tr = el('tr');
      var rs = obj(rowStyles[row.rowKey]);
      if (typeof rs.heightPt === 'number') tr.style.height = pt(rs.heightPt);
      else if (fit) tr.style.height = pt(Math.round(fit.heights[row.rowKey] * 100) / 100);
      content.columns.forEach(function (c, ci) {
        if (merges.covered[i + '|' + ci]) return;   // couverte par une fusion : non dessinée
        var cell = row.cells[c.columnKey] || { value: null, bindingId: null };
        var cs = colStyles[c.columnKey] || {};
        var own = obj(obj(cellStyles[row.rowKey])[c.columnKey]);
        var td = el('td');
        // null = valeur absente (« Non renseigné ») ; '' = cellule volontairement vide.
        var missing = cell.value === null || cell.value === undefined;
        if(cell.formula&&cell.formula.error){td.classList.add('dm-workspace-cell--formula-error');td.title=cell.formula.error+' · '+cell.formula.expr;}
        var fmt = own.format || cs.format || { kind: 'text' };   // format de la cellule (v1.5) > colonne > Texte
        var shown = cellText(cell, fmt), invalidDate = shown.invalidDate;
        td.textContent = shown.text;
        if (missing) td.classList.add('dm-workspace-table__missing');
        td.style.textAlign = cs.align || 'left';
        applyCellLook(td, own, rs, { background: st.bodyBackground });   // cellule > ligne > fond du tableau (thème)
        if (typeof own.highlightColor === 'string' && own.highlightColor && shown.text) {   // P10-17 : surlignage du TEXTE affiché (span derrière les caractères), jamais le fond de la cellule
          var hl = el('span', 'dm-workspace-cell__hl', shown.text);
          hl.style.backgroundColor = own.highlightColor;
          hl.style.setProperty('box-decoration-break', 'clone'); hl.style.setProperty('-webkit-box-decoration-break', 'clone');   // chaque ligne renvoyée garde son surlignage
          td.textContent = '';
          td.appendChild(hl);
        }
        var fx = cfCells[row.rowKey] && cfCells[row.rowKey][c.columnKey];
        if (fx) applyConditional(td, fx, missing || !!(cell.formula && cell.formula.error));   // P11-10 : styles effectifs, base intacte
        if (kf < 1 && typeof own.fontSizePt === 'number') td.style.fontSize = pt(fitSize(own.fontSizePt, kf));   // P8-10B
        if (!own.verticalAlign && st.verticalAlign) td.style.verticalAlign = st.verticalAlign;   // P7-20 (D1) : ancrage du tableau
        var cp = cellPadding(st, own), kp = fit ? fit.pad / PAD_PT : 1;
        if (cp) cp = { top: kp * cp.top, right: hx * cp.right, bottom: kp * cp.bottom, left: hx * cp.left };
        else {
          if (compact) td.style.paddingTop = td.style.paddingBottom = compact;
          if (hx < 1) td.style.paddingLeft = td.style.paddingRight = pt(PAD_X_PT * hx);   // P8-10B
        }
        var span = merges.origins[i + '|' + ci] || { rowSpan: 1, colSpan: 1 };
        if (span.rowSpan > 1) td.rowSpan = span.rowSpan;
        if (span.colSpan > 1) td.colSpan = span.colSpan;
        if (span.rowSpan > 1 || span.colSpan > 1) td.classList.add('dm-workspace-table__merged');
        var tdPos = { row: i + offset, col: ci, rowSpan: span.rowSpan, colSpan: span.colSpan, rows: nRows, cols: nCols };
        // P11-12 : sans marges PowerPoint, les marges haute et basse effectives (compactées ou non) absorbent l'excédent de trait (vOnly)
        var vPad = fit ? fit.pad / 2 : PAD_PT / 2;
        cellsBorders.push({ node: td, pos: tdPos, pad: cp || { top: vPad, bottom: vPad, left: 0, right: 0 }, vOnly: !cp, borders: cellBorders(tdPos, border, own.borders, borderColor) });   // TASK 07
        td.title = invalidDate ? 'Date non valide : valeur brute conservée (' + td.textContent + ').' : td.textContent;   // TASK 05
        if (cell.bindingId) td.setAttribute('data-dm-binding-id', cell.bindingId);
        td.setAttribute('data-dm-row', row.rowKey);
        td.setAttribute('data-dm-col', c.columnKey);
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    resolveSharedEdges(cellsBorders);
    edgeHalves(cellsBorders);
    cellsBorders.forEach(applyBorders);
    body.appendChild(table);
  }

  DM.workspace = DM.workspace || {};
  DM.workspace.tables = Object.freeze({ render: render, mergeMap: mergeMap, naturalHeights: naturalHeights, rowLayout: rowLayout, columnWidthsPt: columnWidthsPt,
    borderCells: borderCells, frameBorderInsetPt: frameBorderInsetPt, cellPadding: cellPadding, displayFormat: displayFormat, fitSize: fitSize });
})(window.DeckMaker = window.DeckMaker || {});
