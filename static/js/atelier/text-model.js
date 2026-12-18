/* =============================================================================
   Trame — ATELIER — MODÈLE DU TEXTE STRUCTURÉ (poc-2, contrat commun v1.2 § 4 et § 5)
   -----------------------------------------------------------------------------
   Opérations PURES sur content.paragraphs (paragraphes → passages) : style d'une
   partie du texte, saisie, suppression, coupure et fusion de paragraphes, collage,
   listes à puces ou numérotées, niveaux. Aucune lecture du DOM, aucune écriture
   d'état : chaque fonction renvoie de nouveaux paragraphes (l'entrée n'est jamais
   modifiée), normalisés par DeckMaker.utils.text.normalize.

   Position : { p: indice du paragraphe, o: décalage en caractères dans le
   paragraphe } ; un « \n » DANS un passage est un saut de ligne (Maj+Entrée).
   Plage : { start, end } avec start ≤ end.
   Style effectif d'un passage : sa clé si elle est renseignée, sinon celle de la
   zone (element.style) pour fontFamily, fontSizePt, bold, italic, underline,
   color, sinon false (strike, shadow), 0 (letterSpacingPt : espacement normal) ou null (highlightColor, baseline).

   Publie : DeckMaker.workspace.textModel — Agent 1, étape 5 (TASK 01, T05.5).
   Dépend de : contrats.js.
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts;
  var U = DM.utils;
  var P2 = C.POC2;
  var LIMITS = P2.LIMITS;
  var ZONE_KEYS = ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'color'];
  var BOOL_KEYS = ['bold', 'italic', 'underline', 'strike', 'shadow'];
  var INDENT_STEP = 27;   // pt par niveau (contrat § 5.3)

  function clone(x) { return U.clone(x); }
  function isBlank(v) { return v === null || v === undefined; }
  function normalize(paras) { return U.text.normalize(paras); }

  /* --- Positions et longueurs ------------------------------------------------ */
  function paraText(p) { return p.runs.map(function (r) { return r.text; }).join(''); }
  function paraLength(p) { return paraText(p).length; }
  function cmp(a, b) { return a.p - b.p || a.o - b.o; }
  function range(a, b) { return cmp(a, b) <= 0 ? { start: a, end: b } : { start: b, end: a }; }
  function collapsed(r) { return cmp(r.start, r.end) === 0; }
  function totalChars(paras) { return paras.reduce(function (n, p) { return n + paraLength(p); }, 0); }
  function clampPos(paras, pos) {
    var p = Math.max(0, Math.min(paras.length - 1, pos.p));
    return { p: p, o: Math.max(0, Math.min(paraLength(paras[p]), pos.o)) };
  }

  /* --- Styles ----------------------------------------------------------------- */
  function defaultFor(key, zone) {
    if (ZONE_KEYS.indexOf(key) !== -1 && zone && !isBlank(zone[key])) return zone[key];
    if (key === 'letterSpacingPt') return 0;   // espacement normal : la clé n'est pas écrite (T05.6)
    return BOOL_KEYS.indexOf(key) !== -1 ? false : null;
  }
  function effective(style, key, zone) {
    return style && !isBlank(style[key]) ? style[key] : defaultFor(key, zone);
  }
  /** Écrit une clé de style ; la valeur par défaut de la zone n'est pas répétée dans le passage (elle hérite). */
  function setKey(style, key, value, zone) {
    if (isBlank(value) || value === defaultFor(key, zone)) delete style[key];
    else style[key] = value;
  }
  /** Style (clés explicites) du caractère avant la position — à défaut celui du premier caractère : le texte saisi le prend. */
  function styleAt(paras, pos) {
    var p = paras[pos.p], acc = 0, last = null;
    for (var i = 0; i < p.runs.length; i++) {
      var r = p.runs[i];
      if (pos.o > acc && pos.o <= acc + r.text.length) return clone(r.style);
      if (r.text.length && !last) last = r;
      acc += r.text.length;
    }
    return clone((pos.o === 0 && last ? last : p.runs[0]).style || {});
  }

  /* --- Découpage des passages ------------------------------------------------- */
  /** Coupe (sur la copie p) le passage qui contient o ; renvoie l'indice du passage qui commence en o. */
  function splitRun(p, o) {
    var acc = 0;
    for (var i = 0; i < p.runs.length; i++) {
      var r = p.runs[i], len = r.text.length;
      if (o === acc) return i;
      if (o < acc + len) {
        p.runs.splice(i, 1, { text: r.text.slice(0, o - acc), style: clone(r.style) }, { text: r.text.slice(o - acc), style: clone(r.style) });
        return i + 1;
      }
      acc += len;
    }
    return p.runs.length;
  }
  function runsBetween(p, s, e) {
    var copy = { runs: clone(p.runs) };
    var i1 = splitRun(copy, s), i2 = splitRun(copy, e);
    return copy.runs.slice(i1, i2);
  }
  /** Passages [début, fin) d'un paragraphe, avec un passage vide du bon style si rien ne reste. */
  function keepRuns(runs, fallbackStyle) {
    var kept = runs.filter(function (r) { return r.text.length; });
    return kept.length ? kept : [{ text: '', style: clone(fallbackStyle || {}) }];
  }
  function propsOf(p) {
    var q = {};
    Object.keys(p).forEach(function (k) { if (k !== 'runs') q[k] = clone(p[k]); });
    return q;
  }

  /* --- Limites du contrat (§ 4.6) ------------------------------------------------ */
  function withinLimits(paras) {
    if (paras.length < 1 || paras.length > LIMITS.paragraphs) return false;
    if (totalChars(paras) > LIMITS.textChars) return false;
    return paras.every(function (p) { return p.runs.length >= 1 && p.runs.length <= LIMITS.runsPerParagraph; });
  }
  function result(paras, pos, extra) {
    var n = normalize(paras);
    if (!withinLimits(n)) {
      return { ok: false, message: 'Limite de la zone de texte atteinte (' + LIMITS.paragraphs + ' paragraphes, ' +
        LIMITS.textChars + ' caractères, ' + LIMITS.runsPerParagraph + ' mises en forme par paragraphe) : modification refusée.' };
    }
    var r = { ok: true, paragraphs: n, pos: pos ? clampPos(n, pos) : null };
    Object.keys(extra || {}).forEach(function (k) { r[k] = extra[k]; });
    return r;
  }

  /* --- Style d'une partie du texte -------------------------------------------- */
  function forEachSlice(paras, rg, fn) {
    for (var i = rg.start.p; i <= rg.end.p; i++) {
      var p = paras[i];
      var s = i === rg.start.p ? rg.start.o : 0, e = i === rg.end.p ? rg.end.o : paraLength(p);
      fn(p, i, s, e);
    }
  }
  /** Applique une clé de passage à la plage. Un paragraphe vide entièrement couvert la reçoit aussi (saisie future). */
  function applyRunStyle(paras, rg, key, value, zone) {
    if (P2.RUN_STYLE_KEYS.indexOf(key) === -1) return { ok: false, message: 'Propriété de texte inconnue : ' + key + '.' };
    var out = clone(paras);
    forEachSlice(out, rg, function (p, i, s, e) {
      if (s === e && !(paraLength(p) === 0 && !collapsed(rg))) return;
      var i1 = splitRun(p, s), i2 = paraLength(p) === 0 ? 1 : splitRun(p, e);
      for (var k = i1; k < i2; k++) setKey(p.runs[k].style, key, value, zone);
    });
    return result(out, rg.end);
  }
  /** État de chaque clé sur la plage : valeur commune, ou 'mixed'. Plage vide : style au curseur (+ style en attente). */
  function rangeState(paras, rg, zone, pending) {
    var state = {};
    if (collapsed(rg)) {
      var st = styleAt(paras, rg.start);
      Object.keys(pending || {}).forEach(function (k) { st[k] = pending[k]; });
      P2.RUN_STYLE_KEYS.forEach(function (k) { state[k] = effective(st, k, zone); });
    } else {
      var seen = {};
      forEachSlice(paras, rg, function (p, i, s, e) {
        runsBetween(p, s, e).forEach(function (r) {
          if (!r.text.length) return;
          P2.RUN_STYLE_KEYS.forEach(function (k) {
            var v = effective(r.style, k, zone);
            if (!(k in seen)) seen[k] = v; else if (seen[k] !== v) seen[k] = 'mixed';
          });
        });
      });
      P2.RUN_STYLE_KEYS.forEach(function (k) { state[k] = k in seen ? seen[k] : effective(styleAt(paras, rg.start), k, zone); });
    }
    var ps = paras.slice(rg.start.p, rg.end.p + 1);
    var common = function (fn) { var v = fn(ps[0]); return ps.every(function (p) { return fn(p) === v; }) ? v : 'mixed'; };
    state.listType = common(function (p) { return p.list ? p.list.type : null; });
    state.level = common(function (p) { return p.level || 0; });
    state.align = common(function (p) { return p.align || (zone && zone.align) || 'left'; });
    // interligne commun ({ mode, value }, null = simple) ou 'mixed' : coche du menu et valeur proposée (T05.6)
    var ls = common(function (p) { return p.lineSpacing ? p.lineSpacing.mode + ':' + p.lineSpacing.value : ''; });
    state.lineSpacing = ls === 'mixed' ? 'mixed' : ls ? clone(ps[0].lineSpacing) : null;
    return state;
  }
  /** Gras, italique… : activé partout s'il ne l'est pas déjà sur toute la plage, sinon retiré. */
  function toggleRunStyle(paras, rg, key, zone) {
    return applyRunStyle(paras, rg, key, rangeState(paras, rg, zone)[key] !== true, zone);
  }

  /* --- Saisie, suppression, paragraphes ------------------------------------------- */
  function insertRuns(paras, pos, runs) {
    var out = clone(paras), p = out[pos.p];
    var i = splitRun(p, pos.o);
    Array.prototype.splice.apply(p.runs, [i, 0].concat(clone(runs)));
    var len = runs.reduce(function (n, r) { return n + r.text.length; }, 0);
    return { paras: out, pos: { p: pos.p, o: pos.o + len } };
  }
  function deleteRaw(paras, rg) {
    if (collapsed(rg)) return clone(paras);
    var out = clone(paras), a = out[rg.start.p], b = out[rg.end.p];
    var keepStyle = styleAt(paras, rg.start);
    var before = runsBetween(a, 0, rg.start.o), after = runsBetween(b, rg.end.o, paraLength(b));
    var merged = propsOf(a);
    merged.runs = keepRuns(before.concat(after), keepStyle);
    out.splice(rg.start.p, rg.end.p - rg.start.p + 1, merged);
    return out;
  }
  function deleteRange(paras, rg) { return result(deleteRaw(paras, rg), rg.start); }
  /** Coupe le paragraphe au curseur (Entrée) : le nouveau reprend les réglages du paragraphe et le style du caractère. */
  function splitRaw(paras, pos) {
    var out = clone(paras), p = out[pos.p], st = styleAt(paras, pos);
    var left = propsOf(p), right = propsOf(p);
    left.runs = keepRuns(runsBetween(p, 0, pos.o), st);
    right.runs = keepRuns(runsBetween(p, pos.o, paraLength(p)), st);
    out.splice(pos.p, 1, left, right);
    return out;
  }
  function splitParagraph(paras, rg) {
    var del = deleteRaw(paras, rg);
    return result(splitRaw(del, rg.start), { p: rg.start.p + 1, o: 0 });
  }
  /**
   * Remplace la plage par du texte : « \n » = nouveau paragraphe (collage de lignes, comme PowerPoint), sauf si
   * lineBreaks (Maj+Entrée) : « \n » reste un saut de ligne dans le passage. style : style des caractères saisis.
   */
  function insertText(paras, rg, text, style, lineBreaks) {
    text = String(text).replace(/\r\n?/g, '\n');
    var cur = deleteRaw(paras, rg), pos = rg.start;
    var st = style ? clone(style) : styleAt(paras, rg.start);
    var lines = lineBreaks ? [text] : text.split('\n');
    lines.forEach(function (line, i) {
      if (i > 0) { cur = splitRaw(cur, pos); pos = { p: pos.p + 1, o: 0 }; }
      if (line) { var r = insertRuns(cur, pos, [{ text: line, style: st }]); cur = r.paras; pos = r.pos; }
    });
    return result(cur, pos);
  }
  /** Extrait la plage en paragraphes autonomes (copier) ; le premier et le dernier sont coupés. */
  function extractFragment(paras, rg) {
    var out = [];
    forEachSlice(paras, rg, function (p, i, s, e) {
      var q = propsOf(p);
      q.runs = keepRuns(runsBetween(p, s, e), styleAt(paras, { p: i, o: s }));
      out.push(q);
    });
    return normalize(out);
  }
  /** Colle des paragraphes (copie interne, styles conservés) à la place de la plage. */
  function insertFragment(paras, rg, frag) {
    if (!Array.isArray(frag) || !frag.length) return result(paras, rg.start);
    var cur = deleteRaw(paras, rg), pos = rg.start;
    if (frag.length === 1) {
      var one = insertRuns(cur, pos, frag[0].runs.filter(function (r) { return r.text.length; }));
      return result(one.paras, one.pos);
    }
    var host = cur[pos.p];
    var head = propsOf(host), tail = propsOf(frag[frag.length - 1]);
    head.runs = keepRuns(runsBetween(host, 0, pos.o).concat(clone(frag[0].runs)), styleAt(cur, pos));
    var lastRuns = clone(frag[frag.length - 1].runs).filter(function (r) { return r.text.length; });
    tail.runs = keepRuns(lastRuns.concat(runsBetween(host, pos.o, paraLength(host))), styleAt(cur, pos));
    var middle = clone(frag.slice(1, -1));
    Array.prototype.splice.apply(cur, [pos.p, 1, head].concat(middle, [tail]));
    var endO = lastRuns.reduce(function (n, r) { return n + r.text.length; }, 0);
    return result(cur, { p: pos.p + frag.length - 1, o: endO });
  }

  /* --- Paragraphes : alignement, listes, niveaux --------------------------------------- */
  function mapParagraphs(paras, rg, fn) {
    var out = clone(paras);
    for (var i = rg.start.p; i <= rg.end.p; i++) fn(out[i], i);
    return out;
  }
  function setAlign(paras, rg, value, zone) {
    if (C.TEXT_ALIGNS.indexOf(value) === -1) return { ok: false, message: 'Alignement inconnu : ' + value + '.' };
    return result(mapParagraphs(paras, rg, function (p) {
      if (value === ((zone && zone.align) || 'left')) delete p.align; else p.align = value;
    }), rg.end);
  }
  /** Puces ou numéros : posés sur tous les paragraphes de la plage, ou retirés s'ils y sont déjà tous. */
  function toggleList(paras, rg, type) {
    if (P2.LIST_TYPES.indexOf(type) === -1) return { ok: false, message: 'Type de liste inconnu : ' + type + '.' };
    var all = paras.slice(rg.start.p, rg.end.p + 1).every(function (p) { return p.list && p.list.type === type; });
    return result(mapParagraphs(paras, rg, function (p) {
      if (all) p.list = null;
      else if (!p.list || p.list.type !== type) p.list = { type: type };
    }), rg.end);
  }
  /** Options d'une liste (caractère de puce, format et début de numérotation) : la liste est créée au besoin. */
  function setListOptions(paras, rg, type, options) {
    var keys = type === 'bullet' ? P2.BULLET_KEYS : P2.NUMBER_KEYS;
    var bad = Object.keys(options || {}).filter(function (k) { return keys.indexOf(k) === -1 || k === 'type'; });
    if (P2.LIST_TYPES.indexOf(type) === -1 || bad.length) return { ok: false, message: 'Option de liste inconnue : ' + bad.join(', ') + '.' };
    return result(mapParagraphs(paras, rg, function (p) {
      var list = p.list && p.list.type === type ? clone(p.list) : { type: type };
      Object.keys(options).forEach(function (k) { if (isBlank(options[k])) delete list[k]; else list[k] = options[k]; });
      p.list = list;
    }), rg.end);
  }
  /**
   * Interligne et espacement des paragraphes de la plage (contrat § 4.3) : lineSpacing { mode, value },
   * spaceBeforePt, spaceAfterPt ; null retire le réglage (valeur par défaut). TASK 11 (Agent 1).
   */
  function setParagraphFormat(paras, rg, key, value) {
    var L = LIMITS;
    if (key === 'lineSpacing') {
      if (value !== null && !(value && ((value.mode === 'multiple' && value.value >= L.lineMultipleMin && value.value <= L.lineMultipleMax) ||
          (value.mode === 'exact' && value.value >= L.lineExactMin && value.value <= L.lineExactMax)))) {
        return { ok: false, message: 'Interligne attendu : multiple de 0,5 à 5, ou exact de 1 à 400 pt.' };
      }
    } else if (key === 'spaceBeforePt' || key === 'spaceAfterPt') {
      if (value !== null && !(typeof value === 'number' && isFinite(value) && value >= 0 && value <= L.spacePtMax)) {
        return { ok: false, message: 'Espacement attendu de 0 à ' + L.spacePtMax + ' pt.' };
      }
    } else {
      return { ok: false, message: 'Réglage de paragraphe inconnu : ' + key + '.' };
    }
    return result(mapParagraphs(paras, rg, function (p) {
      if (value === null || (key !== 'lineSpacing' && value === 0)) delete p[key]; else p[key] = clone(value);
    }), rg.end);
  }
  /** Niveau ±1 (0 à 8) ; un retrait explicite suit d'un pas de 27 pt. */
  function changeLevel(paras, rg, delta) {
    var moved = 0;
    var out = mapParagraphs(paras, rg, function (p) {
      var level = Math.max(0, Math.min(LIMITS.levelMax, (p.level || 0) + delta));
      if (level === (p.level || 0)) return;
      if (p.indent) p.indent.leftPt = Math.max(0, Math.min(LIMITS.indentLeftPtMax, p.indent.leftPt + (level - (p.level || 0)) * INDENT_STEP));
      p.level = level;
      moved += 1;
    });
    return result(out, rg.end, { changed: moved });
  }

  /* --- Toute la zone (élément sélectionné, hors édition) ---------------------------------- */
  function wholeRange(paras) {
    var last = paras.length - 1;
    return { start: { p: 0, o: 0 }, end: { p: last, o: paraLength(paras[last]) } };
  }
  /**
   * Change une clé de style sur TOUTE la zone, comme PowerPoint quand la zone est sélectionnée : clé de la zone
   * (element.style) et retrait de cette clé dans tous les passages, ou clé posée sur tous les passages si la zone ne la
   * porte pas (barré, surlignage, exposant). Renvoie les changements à valider ensemble : [{ path, value }].
   */
  function zoneStyleChanges(element, key, value) {
    var zone = element.style || {}, paras = element.content.paragraphs;
    var r;
    if (ZONE_KEYS.indexOf(key) !== -1) {
      var cleared = clone(paras);
      cleared.forEach(function (p) { p.runs.forEach(function (run) { delete run.style[key]; }); });
      r = result(cleared, null);
      return r.ok ? [{ path: 'style.' + key, value: value }, { path: 'content.paragraphs', value: r.paragraphs }] : r;
    }
    r = applyRunStyle(paras, wholeRange(paras), key, value, zone);
    return r.ok ? [{ path: 'content.paragraphs', value: r.paragraphs }] : r;
  }
  function zoneState(element) {
    return rangeState(element.content.paragraphs, wholeRange(element.content.paragraphs), element.style || {});
  }

  /* --- Phase 6 (P6-17 à P6-19) : champs dynamiques ----------------------------------------------------------
     Un champ occupe un caractère objet (U+FFFC) ; sa position { p, o } est celle de ce caractère. Toutes ces opérations
     ne touchent que le champ visé : les autres passages (texte, styles, autres champs) sont repris tels quels. */
  var OBJ = String.fromCharCode(0xFFFC);
  /** Champs de la zone, dans l'ordre de lecture : [{ p, o, field, style }]. */
  function fieldsOf(paras) {
    var out = [];
    paras.forEach(function (p, pi) {
      var o = 0;
      p.runs.forEach(function (r) { if (r.field) out.push({ p: pi, o: o, field: clone(r.field), style: clone(r.style || {}) }); o += r.text.length; });
    });
    return out;
  }
  function fieldAtPos(paras, pos) {
    return fieldsOf(paras).filter(function (x) { return x.p === pos.p && x.o === pos.o; })[0] || null;
  }
  /** Champs contenus (même partiellement) dans la plage. */
  function fieldsInRange(paras, rg) {
    return fieldsOf(paras).filter(function (x) { return cmp({ p: x.p, o: x.o }, rg.start) >= 0 && cmp({ p: x.p, o: x.o + 1 }, rg.end) <= 0; });
  }
  /** Insère un champ à la place de la plage, avec le style donné (celui du texte remplacé ou du curseur). */
  function insertFieldStyled(paras, rg, field, style) {
    return insertFragment(paras, rg, [{ runs: [{ text: OBJ, style: clone(style || {}), field: clone(field) }], level: 0, list: null }]);
  }
  /** Remplace la configuration du champ situé en pos (style et texte voisin inchangés). */
  function replaceFieldAt(paras, pos, field) {
    if (!fieldAtPos(paras, pos)) return { ok: false, message: 'Champ introuvable à cette position : rien n\'a été modifié.' };
    var out = clone(paras), p = out[pos.p], i = splitRun(p, pos.o);
    p.runs[i] = { text: OBJ, style: clone(p.runs[i].style || {}), field: clone(field) };
    return result(out, null);
  }
  /** Délier : le champ devient un texte statique égal à son dernier affichage, avec le même style. */
  function unlinkFieldAt(paras, pos, displayed) {
    if (!fieldAtPos(paras, pos)) return { ok: false, message: 'Champ introuvable à cette position : rien n\'a été modifié.' };
    var out = clone(paras), p = out[pos.p], i = splitRun(p, pos.o);
    p.runs[i] = { text: String(displayed), style: clone(p.runs[i].style || {}) };
    return result(out, null);
  }
  /** Supprimer : le champ et son contenu disparaissent, sans toucher aux autres caractères. */
  function deleteFieldAt(paras, pos) {
    if (!fieldAtPos(paras, pos)) return { ok: false, message: 'Champ introuvable à cette position : rien n\'a été modifié.' };
    return deleteRange(paras, { start: pos, end: { p: pos.p, o: pos.o + 1 } });
  }

  DM.workspace = DM.workspace || {};
  DM.workspace.textModel = Object.freeze({
    fieldsOf: fieldsOf,
    fieldAtPos: fieldAtPos,
    fieldsInRange: fieldsInRange,
    insertFieldStyled: insertFieldStyled,
    replaceFieldAt: replaceFieldAt,
    unlinkFieldAt: unlinkFieldAt,
    deleteFieldAt: deleteFieldAt,
    INDENT_STEP: INDENT_STEP,
    paraText: paraText,
    paraLength: paraLength,
    range: range,
    collapsed: collapsed,
    clampPos: clampPos,
    wholeRange: wholeRange,
    defaultFor: defaultFor,
    effective: effective,
    styleAt: styleAt,
    rangeState: rangeState,
    applyRunStyle: applyRunStyle,
    toggleRunStyle: toggleRunStyle,
    insertText: insertText,
    deleteRange: deleteRange,
    splitParagraph: splitParagraph,
    extractFragment: extractFragment,
    insertFragment: insertFragment,
    insertField: function (paras, rg, field) {
      return insertFragment(paras, rg, [{ runs: [{text: '\uFFFC', style: styleAt(paras, rg.start), field: clone(field)}], level: 0, list: null }]);
    },
    setAlign: setAlign,
    toggleList: toggleList,
    setListOptions: setListOptions,
    changeLevel: changeLevel,
    setParagraphFormat: setParagraphFormat,
    zoneStyleChanges: zoneStyleChanges,
    zoneState: zoneState
  });
})(window.DeckMaker = window.DeckMaker || {});
