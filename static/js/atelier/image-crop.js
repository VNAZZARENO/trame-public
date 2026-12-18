/* =============================================================================
   Trame — ATELIER — ROGNAGE DES IMAGES (T05.24)
   -----------------------------------------------------------------------------
   Rognage NON DESTRUCTIF : l'image source (content.src) n'est jamais modifiée ;
   le rognage est la clé facultative style.crop du contrat poc-2 :
     { left, top, right, bottom } = fractions de la largeur (left, right) et de la
     hauteur (top, bottom) de l'image source, mesurées depuis chaque bord vers
     l'intérieur (convention a:srcRect de PowerPoint, divisée par 100 000).
   Ordre d'application : rognage de la source, puis objectFit appliqué à la partie
   conservée dans le cadre (layout), puis rotation du cadre.

   1. Géométrie PURE (en points, repère du cadre) : rendu, mode Rogner,
      « Réinitialiser le rognage », « Proportions d'origine ».
   2. Session du mode Rogner : cadre de rognage et image entière en
      transparence, poignées, glisser l'image sous le cadre. Rien n'est écrit
      avant la validation, qui donne { layout, crop, objectFit } au Workspace
      (une seule entrée d'historique). Comme PowerPoint : l'image ne bouge pas à
      l'écran, le cadre devient la partie conservée (objectFit « fill »).

   Publie : DeckMaker.workspace.imageCrop — dépend de contrats.js.
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts;
  var SIDES = ['left', 'top', 'right', 'bottom'];
  var ZERO = { left: 0, top: 0, right: 0, bottom: 0 };
  var KEPT_MIN = 0.0101;   // marge sur le 1 % du contrat (cropSumMax 0,99), arrondis compris
  var EPS = 1e-6;
  var HANDLES = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'];

  function clamp(v, a, b) { return Math.min(b, Math.max(a, v)); }
  function num(v) { return typeof v === 'number' && isFinite(v); }
  function round(v, d) { var f = Math.pow(10, d); return Math.round(v * f) / f; }

  /* --- Taille d'origine des images (cache par adresse) ----------------------------------------------- */
  var natural = {};
  function rememberNatural(src, w, h) { if (src && w > 0 && h > 0) natural[src] = w / h; }
  function naturalAspect(src) { return natural[src] || null; }
  /** done(rapport largeur / hauteur, ou null si l'image est illisible ou sans taille propre). */
  function loadNatural(src, done) {
    if (!src) { done(null); return; }
    if (natural[src]) { done(natural[src]); return; }
    var img = new Image();
    img.onload = function () { rememberNatural(src, img.naturalWidth, img.naturalHeight); done(naturalAspect(src)); };
    img.onerror = function () { done(null); };
    img.src = src;
  }

  /* --- 1. Géométrie ------------------------------------------------------------------------------------ */
  /** Rognage d'un élément : { left, top, right, bottom } ou null (absent, null, nul, ou hors contrat : image entière). */
  function cropOf(element) {
    var c = element && element.style && element.style.crop;
    if (!c || typeof c !== 'object') return null;
    var max = C.POC2.LIMITS.cropSumMax;
    if (!SIDES.every(function (k) { return num(c[k]) && c[k] >= 0 && c[k] <= 1; }) || c.left + c.right > max || c.top + c.bottom > max) return null;
    return SIDES.some(function (k) { return c[k] > 0; }) ? { left: c.left, top: c.top, right: c.right, bottom: c.bottom } : null;
  }
  function fitOf(element) { return (element && element.style && element.style.objectFit) || 'contain'; }   // comme le rendu

  /** Où s'affiche la partie conservée (pt, origine en haut à gauche du cadre W × H). Rapport inconnu : comme « fill ». */
  function keptRect(W, H, fit, crop, aspect) {
    var c = crop || ZERO;
    if ((fit !== 'contain' && fit !== 'cover') || !(aspect > 0)) return { x: 0, y: 0, w: W, h: H };
    var ka = aspect * (1 - c.left - c.right) / (1 - c.top - c.bottom);
    var wide = W / H > ka;
    var byHeight = fit === 'cover' ? !wide : wide;
    var w = byHeight ? H * ka : W, h = byHeight ? H : W / ka;
    return { x: (W - w) / 2, y: (H - h) / 2, w: w, h: h };
  }
  /** Image entière (même repère) déduite de la partie conservée. */
  function fullRect(kept, crop) {
    var c = crop || ZERO, fw = kept.w / (1 - c.left - c.right), fh = kept.h / (1 - c.top - c.bottom);
    return { x: kept.x - c.left * fw, y: kept.y - c.top * fh, w: fw, h: fh };
  }
  function setBox(node, x, y, w, h) {   // fractions → pourcentages du parent
    node.style.left = (x * 100) + '%';
    node.style.top = (y * 100) + '%';
    node.style.width = (w * 100) + '%';
    node.style.height = (h * 100) + '%';
  }
  /** Rendu d'une image rognée : clip = partie conservée dans le cadre, img = image entière dans le clip. */
  function placeCropped(clip, img, element, slideW, slideH) {
    var l = element.layout, W = l.width * slideW, H = l.height * slideH;
    var c = cropOf(element) || ZERO;
    var k = keptRect(W, H, fitOf(element), c, naturalAspect(element.content && element.content.src));
    setBox(clip, k.x / W, k.y / H, k.w / W, k.h / H);
    var kw = 1 - c.left - c.right, kh = 1 - c.top - c.bottom;
    setBox(img, -c.left / kw, -c.top / kh, 1 / kw, 1 / kh);
  }

  /** Repère : centre du cadre, axes du cadre pivoté (pt). */
  function frameOf(layout, slideW, slideH) {
    var a = (layout.rotation || 0) * Math.PI / 180;
    return { W: layout.width * slideW, H: layout.height * slideH, cos: Math.cos(a), sin: Math.sin(a), rotation: layout.rotation || 0,
      cx: (layout.x + layout.width / 2) * slideW, cy: (layout.y + layout.height / 2) * slideH, SW: slideW, SH: slideH };
  }
  /** Rectangle du repère local → layout (fractions de la slide), même rotation que le cadre d'origine. */
  function layoutOf(fr, r) {
    var lx = r.x + r.w / 2, ly = r.y + r.h / 2;
    var gx = fr.cx + lx * fr.cos - ly * fr.sin, gy = fr.cy + lx * fr.sin + ly * fr.cos;
    return { x: (gx - r.w / 2) / fr.SW, y: (gy - r.h / 2) / fr.SH, width: r.w / fr.SW, height: r.h / fr.SH, rotation: fr.rotation };
  }
  function rectOf(fr, l) {   // inverse de layoutOf
    var gx = (l.x + l.width / 2) * fr.SW - fr.cx, gy = (l.y + l.height / 2) * fr.SH - fr.cy;
    var lx = gx * fr.cos + gy * fr.sin, ly = -gx * fr.sin + gy * fr.cos;
    var w = l.width * fr.SW, h = l.height * fr.SH;
    return { x: lx - w / 2, y: ly - h / 2, w: w, h: h };
  }
  function inside(l) { return l.x >= -EPS && l.y >= -EPS && l.x + l.width <= 1 + EPS && l.y + l.height <= 1 + EPS; }
  /** P12-17 : cadre admis dans l'espace de travail (hors slide permis). */
  function touches(l) { return DM.utils.layoutInWorkspace(l); }   // exporté par DM.utils (contrats.js), pas par DM.contracts
  /** Arrondi au dix-millième (comme setLayout du Workspace) ; un cadre dans la slide y reste après l'arrondi. */
  function round4Layout(l) {
    var o = { x: round(l.x, 4), y: round(l.y, 4), width: round(l.width, 4), height: round(l.height, 4), rotation: l.rotation };
    if (l.x >= -EPS && o.x < 0) o.x = 0;
    if (l.y >= -EPS && o.y < 0) o.y = 0;
    if (l.x + l.width <= 1 + EPS && o.x + o.width > 1) o.x = round(1 - o.width, 4);
    if (l.y + l.height <= 1 + EPS && o.y + o.height > 1) o.y = round(1 - o.height, 4);
    return o;
  }
  /** Rognage de r dans l'image entière f (bornes du contrat garanties). null : aucun rognage. */
  function cropBetween(f, r) {
    var c = {
      left: (r.x - f.x) / f.w, top: (r.y - f.y) / f.h,
      right: (f.x + f.w - r.x - r.w) / f.w, bottom: (f.y + f.h - r.y - r.h) / f.h
    };
    SIDES.forEach(function (k) { c[k] = round(clamp(c[k], 0, 1), 6); if (c[k] < 1e-6) c[k] = 0; });
    var max = C.POC2.LIMITS.cropSumMax;
    [['left', 'right'], ['top', 'bottom']].forEach(function (p) {
      var s = c[p[0]] + c[p[1]];
      if (s > max) { c[p[0]] = Math.floor(c[p[0]] * max / s * 1e6) / 1e6; c[p[1]] = Math.floor(c[p[1]] * max / s * 1e6) / 1e6; }
      // arrondis flottants : la borne du contrat est garantie, au millionième près sur le plus grand des deux côtés
      for (var i = 0; i < 10 && c[p[0]] + c[p[1]] > max; i++) {
        var k = c[p[0]] >= c[p[1]] ? p[0] : p[1];
        c[k] = round(Math.max(0, c[k] - 1e-6), 6);
      }
    });
    return SIDES.some(function (k) { return c[k] > 0; }) ? c : null;
  }
  /** Ramène un layout dans l'espace de travail sans le déformer (P12-17 : la slide n'est plus une borne) : réduction
      homothétique autour du centre, puis décalage, seulement au-delà de ±layoutSpan slides. */
  function fitInSlide(l) {
    var span = C.LIMITS.layoutSpan;
    var s = Math.min(1, span / l.width, span / l.height);
    var w = l.width * s, h = l.height * s;
    var x = l.x + (l.width - w) / 2, y = l.y + (l.height - h) / 2;
    return { layout: { x: clamp(x, -span, span - w), y: clamp(y, -span, span - h), width: w, height: h, rotation: l.rotation }, scaled: s < 1 - EPS };
  }

  /**
   * « Réinitialiser le rognage » : le cadre redevient l'image entière, à la même échelle et au même endroit
   * (comme PowerPoint) ; réduit et recentré seulement s'il ne tient plus dans la slide.
   * @returns {{layout, scaled:boolean, moved:boolean}}
   */
  function uncroppedLayout(element, slideW, slideH, aspect) {
    var fr = frameOf(element.layout, slideW, slideH);
    var kept = keptRect(fr.W, fr.H, fitOf(element), cropOf(element), aspect);
    var full = fullRect(kept, cropOf(element));
    var l = layoutOf(fr, { x: full.x - fr.W / 2, y: full.y - fr.H / 2, w: full.w, h: full.h });
    var f = fitInSlide(l), out = round4Layout(f.layout);
    return { layout: out, scaled: f.scaled, moved: !f.scaled && (Math.abs(out.x - l.x) > 1e-4 || Math.abs(out.y - l.y) > 1e-4) };
  }
  /**
   * « Proportions d'origine » : le cadre prend les proportions de la partie conservée (largeur et centre gardés ;
   * réduit s'il ne tient plus dans la slide). null si le rapport de l'image est inconnu.
   */
  function naturalLayout(element, slideW, slideH, aspect) {
    if (!(aspect > 0)) return null;
    var c = cropOf(element) || ZERO, l = element.layout;
    var ka = aspect * (1 - c.left - c.right) / (1 - c.top - c.bottom);
    var wPt = l.width * slideW, hPt = wPt / ka;
    var next = { x: l.x, y: l.y + (l.height - hPt / slideH) / 2, width: l.width, height: hPt / slideH, rotation: l.rotation || 0 };
    return round4Layout(fitInSlide(next).layout);
  }
  /** Vrai si le cadre a déjà les proportions de la partie conservée (à 0,5 % près). */
  function hasNaturalRatio(element, slideW, slideH, aspect) {
    if (!(aspect > 0)) return true;
    var c = cropOf(element) || ZERO, l = element.layout;
    var ka = aspect * (1 - c.left - c.right) / (1 - c.top - c.bottom);
    return Math.abs((l.width * slideW) / (l.height * slideH) / ka - 1) < 0.005;
  }

  /* --- 2. Session du mode Rogner ---------------------------------------------------------------------- */
  /**
   * @param o { element, slideW, slideH, aspect (null si inconnu), minSize (fraction de la slide, comme le Workspace) }
   */
  function createSession(o) {
    var e = o.element, fr = frameOf(e.layout, o.slideW, o.slideH);
    var crop = cropOf(e), kept = keptRect(fr.W, fr.H, fitOf(e), crop, o.aspect);
    var full = fullRect(kept, crop);
    var F = { x: full.x - fr.W / 2, y: full.y - fr.H / 2, w: full.w, h: full.h };
    var k = { x: kept.x - fr.W / 2, y: kept.y - fr.H / 2, w: kept.w, h: kept.h };
    var x0 = Math.max(k.x, -fr.W / 2), y0 = Math.max(k.y, -fr.H / 2);   // partie visible : conservée ∩ cadre
    var R = { x: x0, y: y0, w: Math.min(k.x + k.w, fr.W / 2) - x0, h: Math.min(k.y + k.h, fr.H / 2) - y0 };
    var initial = { F: F, R: R }, state = { F: F, R: R };
    var strict = false;   // P12-17 : le cadre rogné peut franchir les bords de la slide (espace de travail seulement)
    var view = null, gesture = null;

    function valid(s) { var l = layoutOf(fr, s.R); return strict ? inside(l) : touches(l); }
    function minW(F) { return Math.min(F.w, Math.max(F.w * KEPT_MIN, o.minSize * fr.SW)); }
    function minH(F) { return Math.min(F.h, Math.max(F.h * KEPT_MIN, o.minSize * fr.SH)); }
    function resized(s, dir, lx, ly) {
      var F = s.F, R = s.R, a = R.x, b = R.y, c = R.x + R.w, d = R.y + R.h;
      if (dir.indexOf('w') !== -1) a = clamp(a + lx, F.x, c - minW(F));
      if (dir.indexOf('e') !== -1) c = clamp(c + lx, a + minW(F), F.x + F.w);
      if (dir.indexOf('n') !== -1) b = clamp(b + ly, F.y, d - minH(F));
      if (dir.indexOf('s') !== -1) d = clamp(d + ly, b + minH(F), F.y + F.h);
      return { F: F, R: { x: a, y: b, w: c - a, h: d - b } };
    }
    function panned(s, lx, ly) {   // l'image glisse sous le cadre, qui reste couvert
      var F = s.F, R = s.R;
      return { F: { x: clamp(F.x + lx, R.x + R.w - F.w, R.x), y: clamp(F.y + ly, R.y + R.h - F.h, R.y), w: F.w, h: F.h }, R: R };
    }
    function search(ok) {
      var lo = 0, hi = 1;
      for (var i = 0; i < 24; i++) { var m = (lo + hi) / 2; if (ok(m)) lo = m; else hi = m; }
      return lo;
    }
    /** Poignée tirée de (lx, ly) pt : bloquée au bord de la slide (axe par axe) quand le départ est valide. */
    function dragHandle(s, dir, lx, ly) {
      var next = resized(s, dir, lx, ly);
      if (valid(next) || !valid(s)) return next;
      var tx = search(function (t) { return valid(resized(s, dir, lx * t, 0)); });
      var ty = search(function (t) { return valid(resized(s, dir, lx * tx, ly * t)); });
      return resized(s, dir, lx * tx, ly * ty);
    }

    /* Vue : enfants du nœud de l'élément (pivoté avec lui), en % du cadre d'origine : le zoom ne change rien. */
    function rel(r) { return [(r.x + fr.W / 2) / fr.W, (r.y + fr.H / 2) / fr.H, r.w / fr.W, r.h / fr.H]; }
    function paint() {
      if (!view) return;
      var f = rel(state.F), r = rel(state.R);
      setBox(view.ghost, f[0], f[1], f[2], f[3]);
      setBox(view.win, r[0], r[1], r[2], r[3]);
      setBox(view.frame, r[0], r[1], r[2], r[3]);
      setBox(view.img, (state.F.x - state.R.x) / state.R.w, (state.F.y - state.R.y) / state.R.h, state.F.w / state.R.w, state.F.h / state.R.h);
      var c = cropBetween(state.F, state.R) || ZERO;
      view.root.setAttribute('data-dm-crop', SIDES.map(function (s) { return round(c[s] * 100, 1); }).join(' '));
    }
    function attach(node) {
      var src = e.content.src;
      var root = document.createElement('div');
      root.className = 'dm-crop';
      root.setAttribute('aria-hidden', 'true');
      var ghost = document.createElement('img');
      ghost.className = 'dm-crop__ghost';
      ghost.src = src; ghost.alt = ''; ghost.draggable = false;
      var win = document.createElement('div');
      win.className = 'dm-crop__window';
      var img = document.createElement('img');
      img.className = 'dm-crop__image';
      img.src = src; img.alt = ''; img.draggable = false;
      win.appendChild(img);
      var frame = document.createElement('div');
      frame.className = 'dm-crop__frame';
      HANDLES.forEach(function (d) {
        var h = document.createElement('span');
        h.className = 'dm-crop__handle dm-crop__handle--' + (d.length === 2 ? 'corner' : 'side');
        h.setAttribute('data-crop-dir', d);
        frame.appendChild(h);
      });
      root.appendChild(ghost); root.appendChild(win); root.appendChild(frame);
      node.appendChild(root);
      node.classList.add('dm-workspace-el--cropping');
      view = { root: root, ghost: ghost, win: win, img: img, frame: frame };
      paint();
    }
    /** Pointeur enfoncé sur le cadre de rognage ou sur l'image : vrai si la session le prend en charge. */
    function pointerDown(ev, pxPerPt) {
      if (!view || !view.root.contains(ev.target)) return false;
      var h = ev.target.closest('[data-crop-dir]');
      gesture = { dir: h ? h.getAttribute('data-crop-dir') : 'pan', sx: ev.clientX, sy: ev.clientY, scale: pxPerPt, from: state };
      ev.preventDefault();
      document.addEventListener('pointermove', onMove);
      document.addEventListener('pointerup', onUp);
      document.addEventListener('pointercancel', onUp);
      return true;
    }
    function onMove(ev) {
      if (!gesture) return;
      var dx = (ev.clientX - gesture.sx) / gesture.scale, dy = (ev.clientY - gesture.sy) / gesture.scale;
      var lx = dx * fr.cos + dy * fr.sin, ly = -dx * fr.sin + dy * fr.cos;   // écran → axes du cadre pivoté
      state = gesture.dir === 'pan' ? panned(gesture.from, lx, ly) : dragHandle(gesture.from, gesture.dir, lx, ly);
      paint();
    }
    function onUp() {
      document.removeEventListener('pointermove', onMove);
      document.removeEventListener('pointerup', onUp);
      document.removeEventListener('pointercancel', onUp);
      gesture = null;
    }
    function same(a, b) { return ['x', 'y', 'w', 'h'].every(function (k) { return Math.abs(a[k] - b[k]) < 1e-7; }); }
    function changed() { return !same(state.F, initial.F) || !same(state.R, initial.R); }
    /** Résultat à valider : { layout, crop (null = aucun), objectFit: 'fill' }, ou null si rien n'a changé. */
    function result() {
      if (!changed()) return null;
      var l;
      if (same(state.R, initial.R) && same(initial.R, { x: -fr.W / 2, y: -fr.H / 2, w: fr.W, h: fr.H })) {
        l = JSON.parse(JSON.stringify(e.layout));   // image glissée seule sous le cadre : cadre intact, à l'identique
      } else {
        l = layoutOf(fr, state.R);
        if (!touches(l)) l = fitInSlide(l).layout;   // filet : jamais un cadre hors de la slide
        l = round4Layout(l);
      }
      return { layout: l, crop: cropBetween(state.F, rectOf(fr, l)), objectFit: 'fill' };
    }
    /** Pour les tests et le ruban : rognage en cours (fractions) et cadre en cours (layout). */
    function preview() { return { crop: cropBetween(state.F, state.R), layout: layoutOf(fr, state.R) }; }
    function destroy() {
      onUp();
      if (view && view.root.parentNode) {
        view.root.parentNode.classList.remove('dm-workspace-el--cropping');
        view.root.parentNode.removeChild(view.root);
      }
      view = null;
    }
    return { elementId: e.elementId, snapshot: JSON.stringify(e), attach: attach, pointerDown: pointerDown,
      result: result, preview: preview, changed: changed, destroy: destroy, busy: function () { return !!gesture; } };
  }

  DM.workspace = DM.workspace || {};
  DM.workspace.imageCrop = Object.freeze({
    SIDES: SIDES,
    cropOf: cropOf, fitOf: fitOf, keptRect: keptRect, fullRect: fullRect, placeCropped: placeCropped,
    uncroppedLayout: uncroppedLayout, naturalLayout: naturalLayout, hasNaturalRatio: hasNaturalRatio,
    rememberNatural: rememberNatural, naturalAspect: naturalAspect, loadNatural: loadNatural,
    cropBetween: cropBetween, round4Layout: round4Layout,   // exposées pour les tests de bornes
    createSession: createSession
  });
})(window.DeckMaker = window.DeckMaker || {});
