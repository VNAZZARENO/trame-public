/* ============================================================================
   Deck Maker — Opérations sur les slides (T05.28, lot A)
   Renommer, arrière-plan, sélection de plusieurs slides, dupliquer / supprimer / déplacer un groupe de slides,
   copier-coller de slides et réutilisation de slides d'une autre présentation.

   Fonctions PURES sur le modèle (aucune écriture dans le projet reçu) : le Workspace les applique dans un seul
   commit, donc une seule entrée d'annulation par commande. Contrat POC-2 inchangé : seuls slide.name (texte ou
   null) et slide.background (#RRGGBB ou null) sont écrits ; les copies reçoivent de nouveaux slideId, elementId
   et bindingId (utils.duplicateSlide), les références de séries (seriesId, universeId) sont gardées telles quelles.

   Slides venues d'ailleurs (presse-papiers, autre présentation) : refusées si le format de slide diffère (pas de
   redimensionnement automatique), si leurs éléments sont illisibles, ou si une liaison financière ne peut pas être
   vérifiée dans la présentation cible (autre instance Trame, série inconnue du DataLoader, univers incohérent).
   Publie : DeckMaker.workspace.slideOps.
   ========================================================================== */
(function (DM) {
  'use strict';
  var C = DM.contracts, U = DM.utils;
  DM.workspace = DM.workspace || {};

  var CLIP_KIND = 'trame-slides';
  var CLIP_VERSION = 1;
  var MAX_SLIDES = 200;          // slides au plus par copie ou réutilisation
  var SIZE_TOLERANCE_PT = 0.5;   // arrondis des conversions EMU → points
  var HEX = /^#[0-9A-Fa-f]{6}$/;

  function ok(value) { return { ok: true, value: value }; }
  function fail(message) { return { ok: false, message: message }; }
  function plural(n, one, many) { return n + ' ' + (n > 1 ? many : one); }

  /* --- Nom et arrière-plan --------------------------------------------------------------------------- */

  /** Nom saisi → texte d'une ligne (espaces et caractères de contrôle réduits) ou null si vide. */
  function normalizeName(raw) {
    var s = String(raw === null || raw === undefined ? '' : raw).replace(/[\u0000-\u001F\u007F]+/g, ' ').replace(/\s+/g, ' ').trim();
    if (!s) return ok(null);
    if (s.length > C.LIMITS.nameMaxLength) return fail('Nom trop long : ' + C.LIMITS.nameMaxLength + ' caractères au plus.');
    return ok(s);
  }

  /** Couleur de fond : « #RRGGBB » (majuscules) ou null ; toute autre valeur est refusée. */
  function normalizeBackground(v) {
    if (v === null) return ok(null);
    return typeof v === 'string' && HEX.test(v) ? ok(v.toUpperCase()) : fail('Couleur de fond attendue au format #RRGGBB.');
  }

  /** Notes de l'orateur saisies → texte brut (fins de ligne \n, caractères de contrôle retirés sauf \n et \t) ou null si
   *  vide (clé retirée). Plus de U.NOTES_MAX caractères : refus, ou coupure si cut (slides venues d'ailleurs). */
  function normalizeNotes(raw, cut) {
    var s = String(raw === null || raw === undefined ? '' : raw).replace(/\r\n?/g, '\n').replace(/\u000b/g, '\n')
      .replace(/[\u0000-\u0008\u000b-\u001f\u007f]+/g, '');
    if (!s.trim()) return ok(null);
    var chars = Array.from(s);
    if (chars.length > U.NOTES_MAX) {
      if (!cut) return fail('Notes trop longues : ' + U.NOTES_MAX + ' caractères au plus.');
      s = chars.slice(0, U.NOTES_MAX).join('');
    }
    return ok(s);
  }

  /* --- Sélection de slides ---------------------------------------------------------------------------- */

  /** Identifiants existants, sans doublon, dans l'ordre des slides de la présentation. */
  function orderIds(project, ids) {
    var wanted = {};
    (ids || []).forEach(function (id) { wanted[id] = true; });
    return project.slides.filter(function (s) { return wanted[s.slideId]; }).map(function (s) { return s.slideId; });
  }

  /** Plage de slides entre deux slides (incluses), dans l'ordre de la présentation. */
  function rangeIds(project, fromId, toId) {
    var a = U.findSlide(project, fromId), b = U.findSlide(project, toId);
    if (!b) return [];
    if (!a) return [toId];
    var lo = Math.min(a.index, b.index), hi = Math.max(a.index, b.index);
    return project.slides.slice(lo, hi + 1).map(function (s) { return s.slideId; });
  }

  /** Nombre de slides, d'éléments et de liaisons reliées à une série. */
  function summary(slides) {
    var r = { slides: slides.length, elements: 0, linked: 0 };
    slides.forEach(function (s) {
      r.elements += s.elements.length;
      s.elements.forEach(function (e) { r.linked += (e.bindings || []).filter(function (b) { return b && b.seriesId; }).length; });
    });
    return r;
  }

  /* --- Dupliquer, supprimer, déplacer --------------------------------------------------------------- */

  /** Copies des slides choisies (ordre conservé), à insérer après la dernière d'entre elles. */
  function duplicateSlides(project, ids) {
    var order = orderIds(project, ids);
    if (!order.length) return fail('Aucune slide à dupliquer.');
    var copies = [], idMaps = [];
    order.forEach(function (id) {
      var d = U.duplicateSlide(U.findSlide(project, id).slide);
      copies.push(d.slide);
      idMaps.push({ sourceSlideId: id, idMap: d.idMap });
    });
    return ok({ slides: copies, insertAt: U.findSlide(project, order[order.length - 1]).index + 1, idMaps: idMaps });
  }

  /**
   * Slides restantes après suppression. Toutes supprimées : une slide vierge les remplace (une présentation garde
   * au moins une slide). nextId : slide sélectionnée ensuite (celle qui suit le groupe, sinon celle qui le précède).
   */
  function removeSlides(project, ids) {
    var order = orderIds(project, ids);
    if (!order.length) return fail('Aucune slide à supprimer.');
    var gone = {};
    order.forEach(function (id) { gone[id] = true; });
    var rest = project.slides.filter(function (s) { return !gone[s.slideId]; });
    var replacement = rest.length ? null : U.createBlankSlide();
    var nextId = null;
    if (replacement) nextId = replacement.slideId;
    else {
      var last = U.findSlide(project, order[order.length - 1]).index;
      for (var i = last + 1; i < project.slides.length && !nextId; i++) if (!gone[project.slides[i].slideId]) nextId = project.slides[i].slideId;
      for (var j = U.findSlide(project, order[0]).index - 1; j >= 0 && !nextId; j--) if (!gone[project.slides[j].slideId]) nextId = project.slides[j].slideId;
    }
    return ok({ slides: replacement ? [replacement] : rest, removed: order, replacement: replacement, nextId: nextId });
  }

  /**
   * Nouvel ordre après déplacement d'un groupe de slides : le groupe (ordre conservé, rendu contigu) est inséré
   * à la position `target` parmi les AUTRES slides (0 = au début, autres.length = à la fin).
   * Renvoie { order: [slideId…], changed } ; les slides elles-mêmes ne changent pas.
   */
  function moveSlides(project, ids, target) {
    var order = orderIds(project, ids);
    if (!order.length) return fail('Aucune slide à déplacer.');
    var moving = {};
    order.forEach(function (id) { moving[id] = true; });
    var others = project.slides.filter(function (s) { return !moving[s.slideId]; }).map(function (s) { return s.slideId; });
    var t = Math.max(0, Math.min(others.length, target));
    var next = others.slice(0, t).concat(order, others.slice(t));
    var before = project.slides.map(function (s) { return s.slideId; });
    return ok({ order: next, changed: next.join('\n') !== before.join('\n'), index: t });
  }

  /** Position cible d'un groupe déplacé d'un cran vers le haut (-1) ou le bas (+1), pour moveSlides. */
  function stepTarget(project, ids, delta) {
    var order = orderIds(project, ids);
    if (!order.length) return 0;
    var first = U.findSlide(project, order[0]).index, last = U.findSlide(project, order[order.length - 1]).index;
    // autres slides avant la première du groupe = first moins les slides du groupe avant elle (aucune)
    if (delta < 0) return Math.max(0, first - 1);
    var othersUpToLast = last + 1 - order.length;   // autres slides placées avant la dernière du groupe
    return othersUpToLast + 1;
  }

  /** Position cible d'un glisser-déposer : insertAt = index dans la liste complète où le groupe est déposé. */
  function dropTarget(project, ids, insertAt) {
    var moving = {};
    orderIds(project, ids).forEach(function (id) { moving[id] = true; });
    var n = 0;
    for (var i = 0; i < Math.min(insertAt, project.slides.length); i++) if (!moving[project.slides[i].slideId]) n += 1;
    return n;
  }

  /** Applique un ordre calculé par moveSlides à un brouillon du projet. */
  function applyOrder(draft, order) {
    var byId = {};
    draft.slides.forEach(function (s) { byId[s.slideId] = s; });
    draft.slides = order.map(function (id) { return byId[id]; });
  }

  /* --- Format de slide -------------------------------------------------------------------------------- */

  var RATIOS = [[16 / 9, '16:9'], [4 / 3, '4:3'], [16 / 10, '16:10'], [297 / 210, 'A4 paysage'], [210 / 297, 'A4 portrait']];
  function sizeLabel(size) {
    var s = U.slideSize({ slideSize: size });
    var r = s.widthPt / s.heightPt, name = null;
    RATIOS.forEach(function (x) { if (!name && Math.abs(r - x[0]) < 0.01) name = x[1]; });
    var dims = Math.round(s.widthPt) + ' × ' + Math.round(s.heightPt) + ' pt';
    return name ? name + ' (' + dims + ')' : dims;
  }
  function sameSize(a, b) {
    var x = U.slideSize({ slideSize: a }), y = U.slideSize({ slideSize: b });
    return Math.abs(x.widthPt - y.widthPt) <= SIZE_TOLERANCE_PT && Math.abs(x.heightPt - y.heightPt) <= SIZE_TOLERANCE_PT;
  }
  /** Message de refus d'un format différent ; null si les formats sont identiques. */
  function sizeMismatch(source, target) {
    if (sameSize(source, target)) return null;
    return 'Format de slide incompatible : les slides sources sont au format ' + sizeLabel(source) +
      ', cette présentation au format ' + sizeLabel(target) + '. Le mélange de formats n\'est pas pris en charge pour le moment ' +
      '(aucun redimensionnement automatique) : réutilisez des slides d\'une présentation au même format.';
  }

  /* --- Copier, coller, réutiliser --------------------------------------------------------------------- */

  /** Identité de l'instance Trame (et donc de son DataLoader) qui a produit une copie. */
  function sourceKey() {
    var base = typeof window.TRAME_BASE_URL === 'string' ? window.TRAME_BASE_URL : '';
    return window.location.origin + base;
  }

  /** Charge de copie : slides choisies (copies profondes, ordre de la présentation) et format d'origine. */
  function makePayload(project, ids) {
    var order = orderIds(project, ids);
    return {
      deckmaker: CLIP_KIND, version: CLIP_VERSION, schemaVersion: C.SCHEMA_VERSION,
      source: { key: sourceKey(), projectId: project.projectId, projectName: project.name },
      slideSize: U.slideSize(project),
      slides: order.map(function (id) { return U.clone(U.findSlide(project, id).slide); }),
      // contrat v1.4 : dispositions des slides copiées (rattachées ou recopiées dans la présentation qui les reçoit)
      layouts: DM.workspace.slideStructure.layoutsFor(project, order.map(function (id) { return U.findSlide(project, id).slide; }))
    };
  }
  function isPayload(p) { return !!p && typeof p === 'object' && p.deckmaker === CLIP_KIND && p.version === CLIP_VERSION; }

  /** Texte brut d'une copie de slides (autres applications) : une ligne par slide. */
  function plainText(payload, project) {
    return payload.slides.map(function (s, i) {
      var f = project && U.findSlide(project, s.slideId);
      return 'Slide ' + (f ? f.index + 1 : i + 1) + (s.name ? ' — ' + s.name : '');
    }).join('\r\n');
  }

  /**
   * Contrôle des liaisons d'une slide venue d'ailleurs. Une liaison reliée n'est gardée que si elle vient de la
   * même instance Trame (même DataLoader) ET que la série est connue avec le même univers : sinon, refus explicite.
   */
  function checkBindings(slide, index, payload, target) {
    for (var i = 0; i < slide.elements.length; i++) {
      var e = slide.elements[i];
      for (var j = 0; j < e.bindings.length; j++) {
        var b = e.bindings[j];
        if (!b || typeof b !== 'object') return fail('Slide ' + (index + 1) + ' : liaison illisible.');
        if (b.seriesId === null && b.universeId === null) continue;
        var where = 'Slide ' + (index + 1) + (slide.name ? ' « ' + slide.name + ' »' : '') + ', ' + (e.name || e.kind);
        if (typeof b.seriesId !== 'string' || typeof b.universeId !== 'string' || !b.seriesId || !b.universeId) {
          return fail(where + ' : liaison aux données incomplète (série et univers vont ensemble).');
        }
        if (!payload.source || payload.source.key !== target.sourceKey) {
          return fail(where + ' : liaison à la série ' + b.seriesId + ' venue d\'une autre instance Trame (' +
            (payload.source && typeof payload.source.key === 'string' ? payload.source.key : 'origine inconnue') +
            '). Son DataLoader ne peut pas être vérifié ici : transfert refusé, aucune slide n\'a été ajoutée.');
        }
        if (typeof target.getSeries === 'function') {
          var ser = target.getSeries(b.seriesId);
          if (!ser) return fail(where + ' : série ' + b.seriesId + ' inconnue du DataLoader de cette présentation : transfert refusé.');
          if (ser.universeId !== b.universeId) return fail(where + ' : univers incohérent pour ' + b.seriesId + ' (' + b.universeId + ') : transfert refusé.');
        }
      }
    }
    return ok(true);
  }

  /**
   * Slides prêtes à insérer depuis une charge (copie ou réutilisation). target : { slideSize, sourceKey, getSeries,
   * checkElement(payloadElement) → Result } où checkElement applique les règles du collage d'un élément
   * (version du modèle, migration, images et couleurs non conformes écartées).
   * Renvoie { slides (nouvelles identités), idMaps, report } ou un refus motivé ; rien n'est inséré en cas de refus.
   */
  function prepareIncoming(payload, target) {
    if (!isPayload(payload) || !Array.isArray(payload.slides)) return fail('Contenu du presse-papiers illisible : collage refusé.');
    if (!payload.slides.length) return fail('Aucune slide à coller.');
    if (payload.slides.length > MAX_SLIDES) return fail('Trop de slides à la fois (' + MAX_SLIDES + ' au plus).');
    if (C.READABLE_SCHEMA_VERSIONS.indexOf(payload.schemaVersion) === -1) {
      return fail('Slides copiées depuis une autre version du modèle (' + payload.schemaVersion + ') : collage refusé.');
    }
    var mismatch = sizeMismatch(payload.slideSize, target.slideSize);
    if (mismatch) return fail(mismatch);
    var report = { slides: 0, elements: 0, linked: 0, imagesRemoved: 0, colorsRemoved: 0, namesShortened: 0 };
    var ready = [];
    for (var i = 0; i < payload.slides.length; i++) {
      var s = payload.slides[i];
      if (!s || typeof s !== 'object' || !Array.isArray(s.elements)) return fail('Slide ' + (i + 1) + ' illisible : collage refusé.');
      var name = normalizeName(typeof s.name === 'string' ? s.name : null);
      if (!name.ok) { name = ok(String(s.name).slice(0, C.LIMITS.nameMaxLength).trim() || null); report.namesShortened += 1; }
      var bg = normalizeBackground(s.background === undefined ? null : s.background);
      if (!bg.ok) report.colorsRemoved += 1;
      var slide = { slideId: typeof s.slideId === 'string' && s.slideId ? s.slideId : 'slide-' + i, name: name.value, background: bg.ok ? bg.value : null, elements: [] };
      if (s.hidden === true) slide.hidden = true;                                   // contrat v1.4 : slide masquée
      var notes = normalizeNotes(typeof s.notes === 'string' ? s.notes : null, true);   // notes de l'orateur
      if (notes.value) slide.notes = notes.value;
      if (U.validTemplateRef(s.templateRef)) slide.templateRef = U.clone(s.templateRef);   // slide insérée depuis un modèle
      if (typeof s.layoutId === 'string' && s.layoutId) slide.layoutId = s.layoutId;   // rattachée ci-dessous (adoptLayouts)
      if (Object.prototype.hasOwnProperty.call(s, 'orientation')) {
        if (['portrait', 'landscape'].indexOf(s.orientation) === -1) return fail('Orientation invalide : collage refusé.');
        slide.orientation = s.orientation;
      }
      for (var k = 0; k < s.elements.length; k++) {
        var inc = target.checkElement({ schemaVersion: payload.schemaVersion, element: s.elements[k] });
        if (!inc.ok) return fail('Slide ' + (i + 1) + ' : ' + (inc.error ? inc.error.message : inc.message));
        if (inc.value.imageRemoved) report.imagesRemoved += 1;
        report.colorsRemoved += inc.value.colorsRemoved || 0;
        slide.elements.push(inc.value.element);
      }
      var links = checkBindings(slide, i, payload, target);
      if (!links.ok) return links;
      ready.push(slide);
    }
    var adopted = target.project ? DM.workspace.slideStructure.adoptLayouts(target.project, payload.layouts, ready)
      : { layouts: [], added: 0, detached: ready.filter(function (s) { return !!s.layoutId; }).length };
    if (!target.project) ready.forEach(function (s) { delete s.layoutId; s.elements.forEach(function (e) { delete e.placeholderKey; }); });
    report.layoutsAdded = adopted.added;
    report.layoutsDetached = adopted.detached;
    var copies = [], idMaps = [];
    ready.forEach(function (s) {
      var d = U.duplicateSlide(s);   // nouvelles identités, séries conservées
      copies.push(d.slide);
      idMaps.push({ sourceSlideId: s.slideId, idMap: d.idMap });
    });
    var sum = summary(copies);
    report.slides = sum.slides;
    report.elements = sum.elements;
    report.linked = sum.linked;
    return ok({ slides: copies, idMaps: idMaps, report: report, layouts: adopted.layouts });
  }

  /* --- Fournisseur de présentations (réutilisation) ------------------------------------------------- */

  /** Présentations du serveur Trame (routes existantes GET /api/projets et /api/projets/{id}) ; null hors de Trame. */
  function trameSource() {
    if (typeof window.TRAME_BASE_URL !== 'string' || typeof window.fetch !== 'function') return null;
    var get = function (path) {
      return window.fetch(window.TRAME_BASE_URL + '/api' + path, { headers: { Accept: 'application/json' } }).then(function (r) {
        if (!r.ok) {
          return r.json().then(function (j) { throw new Error((j && j.detail) || ('Erreur ' + r.status)); },
            function () { throw new Error('Erreur ' + r.status); });
        }
        return r.json();
      });
    };
    return {
      list: function () { return get('/projets'); },
      load: function (projectId) { return get('/projets/' + encodeURIComponent(projectId)); },
      depot: function (depotId) { return get('/depots/' + encodeURIComponent(depotId)); }   // manifeste d'import (T05.28, lot C)
    };
  }

  /* --- Diapositives masquées du fichier importé (T05.28, lot C, sans évolution du contrat) -----------
     L'import (conversion.py) ne reprend pas les diapositives masquées ; le manifeste du dépôt (route existante
     GET /api/depots/{id}, lecture.py) les liste avec leur numéro et leur titre. Elles sont signalées, jamais
     perdues en silence ; les conserver demande slide.hidden (spécification à valider). */

  /** Diapositives masquées d'un manifeste de dépôt : [{ numero, titre }] (vide si le manifeste est illisible). */
  function hiddenAtImport(manifest) {
    var list = manifest && Array.isArray(manifest.diapositives) ? manifest.diapositives : [];
    return list.filter(function (d) { return d && d.masquee === true; }).map(function (d) {
      return { numero: typeof d.numero === 'number' ? d.numero : null, titre: typeof d.titre === 'string' ? d.titre : '' };
    });
  }
  /** Libellé court (barre d'état) et explication complète. */
  function hiddenNotice(lost) {
    var n = lost.length, many = n > 1;
    var which = lost.slice(0, 10).map(function (d) { return 'n° ' + d.numero + (d.titre ? ' « ' + d.titre + ' »' : ''); }).join(', ') + (n > 10 ? '…' : '');
    return {
      short: 'PowerPoint : ' + plural(n, 'slide masquée non reprise', 'slides masquées non reprises'),
      long: 'Le fichier PowerPoint d\'origine contient ' + plural(n, 'diapositive masquée', 'diapositives masquées') + ' (' + which + ') ' +
        (many ? 'que l\'import n\'a pas reprises : elles ne sont pas' : 'que l\'import n\'a pas reprise : elle n\'est pas') +
        ' dans cette présentation. Pour ' + (many ? 'les' : 'la') + ' garder, ' + (many ? 'affichez-les' : 'affichez-la') +
        ' dans PowerPoint puis importez de nouveau le fichier.'
    };
  }

  /* --- Dialogue « Réutiliser des slides » ------------------------------------------------------------ */

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }

  /**
   * cfg : { container, source: {list, load}, currentProjectId, targetSize, renderSlide(slide) → Node,
   *         insert(project, slideIds) → Result (le Workspace contrôle et insère), onClose() }.
   * Une seule insertion par ouverture ; Échap ou Annuler ferment sans rien modifier.
   */
  function openReuse(cfg) {
    var overlay = el('div', 'dm-workspace-overlay');
    var box = el('div', 'dm-workspace-dialog dm-workspace-dialog--sheet dm-slide-reuse');
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-labelledby', 'dm-slide-reuse-title');
    var head = el('div', 'dm-workspace-dialog__head');
    var ic = el('span', 'dm-workspace-dialog__icon');
    if (cfg.icon) ic.appendChild(cfg.icon);
    head.appendChild(ic);
    var h = el('h2', 'dm-workspace-dialog__title', 'Réutiliser des slides');
    h.id = 'dm-slide-reuse-title';
    head.appendChild(h);
    box.appendChild(head);
    var body = el('div', 'dm-workspace-sheet dm-slide-reuse__body');
    body.appendChild(el('p', 'dm-workspace-sheet__hint', 'Choisissez une présentation, puis les slides à insérer après la slide sélectionnée. ' +
      'Les copies reçoivent de nouveaux identifiants ; les liaisons aux données sont gardées après vérification. Seul le même format de slide est accepté.'));
    var lab = el('label', 'dm-slide-reuse__label', 'Présentation');
    lab.htmlFor = 'dm-slide-reuse-select';
    var select = el('select', 'dm-ui-input dm-slide-reuse__select');
    select.id = 'dm-slide-reuse-select';
    select.disabled = true;
    select.appendChild(el('option', null, 'Chargement de la liste…'));
    body.appendChild(lab);
    body.appendChild(select);
    var status = el('p', 'dm-slide-reuse__status');
    status.setAttribute('role', 'status');
    body.appendChild(status);
    var tools = el('div', 'dm-workspace-sheet__tools');
    var all = el('button', 'dm-ui-btn dm-ui-btn--sm', 'Tout sélectionner');
    all.type = 'button';
    all.disabled = true;
    tools.appendChild(all);
    var count = el('span', 'dm-workspace-sheet__count');
    tools.appendChild(count);
    body.appendChild(tools);
    var grid = el('ul', 'dm-slide-reuse__grid');
    grid.setAttribute('aria-label', 'Slides de la présentation choisie');
    body.appendChild(grid);
    box.appendChild(body);
    var foot = el('div', 'dm-workspace-dialog__foot');
    var cancel = el('button', 'dm-ui-btn', 'Annuler');
    cancel.type = 'button';
    var go = el('button', 'dm-ui-btn dm-ui-btn--primary', 'Insérer');
    go.type = 'button';
    go.disabled = true;
    foot.appendChild(cancel);
    foot.appendChild(go);
    box.appendChild(foot);
    overlay.appendChild(box);
    cfg.container.appendChild(overlay);

    var loaded = null, picked = {}, closed = false, token = 0;
    function setStatus(text, tone) {
      status.textContent = text || '';
      status.className = 'dm-slide-reuse__status' + (tone ? ' dm-slide-reuse__status--' + tone : '');
    }
    function chosen() { return loaded ? loaded.slides.filter(function (s) { return picked[s.slideId]; }).map(function (s) { return s.slideId; }) : []; }
    function refresh() {
      var n = chosen().length;
      count.textContent = loaded ? n + ' / ' + loaded.slides.length + ' sélectionnée' + (n > 1 ? 's' : '') : '';
      go.disabled = !n;
      go.textContent = n ? 'Insérer ' + plural(n, 'slide', 'slides') : 'Insérer';
      all.textContent = loaded && n === loaded.slides.length ? 'Tout désélectionner' : 'Tout sélectionner';
    }
    function close() {
      if (closed) return;
      closed = true;
      document.removeEventListener('keydown', onKey, true);
      if (overlay.parentNode) overlay.parentNode.removeChild(overlay);
      cfg.onClose();
    }
    function onKey(e) {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); return; }
      e.stopPropagation();   // les raccourcis du Workspace ne s'appliquent pas derrière le dialogue
    }
    function showSlides(p) {
      grid.textContent = '';
      picked = {};
      loaded = p;
      var w = 168;
      p.slides.forEach(function (s, i) {
        var li = el('li', 'dm-slide-reuse__item');
        var id = 'dm-slide-reuse-' + i;
        var box2 = el('input');
        box2.type = 'checkbox';
        box2.id = id;
        box2.setAttribute('data-dm-slide-id', s.slideId);
        var lab2 = el('label', 'dm-slide-reuse__pick');
        lab2.htmlFor = id;
        var frame = el('div', 'dm-slide-reuse__frame');
        var size = U.slideSize(p, s);
        frame.style.setProperty('--dm-slide-aspect-ratio', size.widthPt + ' / ' + size.heightPt);
        frame.style.aspectRatio = size.widthPt + ' / ' + size.heightPt;
        frame.style.height = 'auto';
        frame.style.setProperty('--dm-workspace-scale', String(w / size.widthPt));
        frame.appendChild(cfg.renderSlide(s, p));
        lab2.appendChild(frame);
        lab2.appendChild(el('span', 'dm-slide-reuse__name', (i + 1) + (s.name ? ' — ' + s.name : '')));
        box2.addEventListener('change', function () { picked[s.slideId] = box2.checked; li.classList.toggle('dm-slide-reuse__item--on', box2.checked); refresh(); });
        li.appendChild(box2);
        li.appendChild(lab2);
        grid.appendChild(li);
      });
      all.disabled = !p.slides.length;
      refresh();
    }
    function choose(projectId) {
      var my = ++token;
      loaded = null;
      grid.textContent = '';
      all.disabled = true;
      refresh();
      if (!projectId) { setStatus(''); return; }
      setStatus('Chargement de la présentation…');
      cfg.source.load(projectId).then(function (p) {
        if (closed || my !== token) return;
        if (!p || !Array.isArray(p.slides)) { setStatus('Présentation illisible.', 'error'); return; }
        var mismatch = sizeMismatch(p.slideSize, cfg.targetSize);
        if (mismatch) { setStatus(mismatch, 'error'); return; }   // aucune miniature : rien ne peut être inséré
        setStatus(plural(p.slides.length, 'slide', 'slides') + ' — format ' + sizeLabel(p.slideSize) + '.');
        showSlides(p);
      }, function (err) {
        if (closed || my !== token) return;
        setStatus('Présentation indisponible : ' + (err && err.message || err) + '. Rien n\'a été inséré.', 'error');   // aucun nouvel essai silencieux
      });
    }
    select.addEventListener('change', function () { choose(select.value); });
    all.addEventListener('click', function () {
      if (!loaded) return;
      var on = chosen().length !== loaded.slides.length;
      Array.prototype.forEach.call(grid.querySelectorAll('input[type=checkbox]'), function (c) {
        c.checked = on;
        picked[c.getAttribute('data-dm-slide-id')] = on;
        c.closest('li').classList.toggle('dm-slide-reuse__item--on', on);
      });
      refresh();
    });
    cancel.addEventListener('click', close);
    overlay.addEventListener('pointerdown', function (e) { if (e.target === overlay) close(); });
    go.addEventListener('click', function () {
      var ids = chosen();
      if (!loaded || !ids.length) return;
      var r = cfg.insert(loaded, ids);
      if (r && r.ok) close();
      else setStatus((r && (r.message || (r.error && r.error.message))) || 'Insertion refusée.', 'error');
    });
    document.addEventListener('keydown', onKey, true);

    cfg.source.list().then(function (list) {
      if (closed) return;
      var others = (Array.isArray(list) ? list : []).filter(function (p) { return p && p.projectId !== cfg.currentProjectId; });
      select.textContent = '';
      if (!others.length) {
        select.appendChild(el('option', null, 'Aucune autre présentation'));
        setStatus('Aucune autre présentation n\'est disponible sur ce serveur.');
        return;
      }
      var none = el('option', null, '— Choisir une présentation —');
      none.value = '';
      select.appendChild(none);
      others.forEach(function (p) {
        var o = el('option', null, p.name + (typeof p.slideCount === 'number' ? ' (' + plural(p.slideCount, 'slide', 'slides') + ')' : ''));
        o.value = p.projectId;
        select.appendChild(o);
      });
      select.disabled = false;
      select.focus();
    }, function (err) {
      if (closed) return;
      select.textContent = '';
      select.appendChild(el('option', null, 'Liste indisponible'));
      setStatus('Liste des présentations indisponible : ' + (err && err.message || err) + '.', 'error');
    });
    cancel.focus();
    return { close: close };
  }

  /* --- Dispositions (T05.28, lot D) --------------------------------------------------------------------
     Contrat v1.4 : une slide est rattachée à une disposition de la présentation (layoutId) ; ses zones aux emplacements
     de cette disposition (placeholderKey) ; son décor est marqué (decor: true). Dispositions PowerPoint importées
     (position, style, consigne et décor de chaque disposition) et dispositions Trame ci-dessous (zones de texte à
     positions fixes, enregistrées dans la présentation à leur première utilisation). Opérations : slideStructure.
     Décor d'une slide : éléments marqués decor ; pour une slide d'un ancien projet (sans disposition ni marqueur),
     éléments verrouillés non reliés à une série, comme l'import les écrivait (« Masque — … »). */

  var MUTED = '#475467';
  var TITLE = { key: 'title-0', name: 'Titre', text: 'Titre de la slide', box: [0.05, 0.05, 0.9, 0.13], sizePt: 32, bold: true, verticalAlign: 'middle' };
  var LAYOUTS = [
    { key: 'blank', name: 'Vierge', zones: [] },
    { key: 'title', name: 'Diapositive de titre', zones: [
      { key: 'title-0', name: 'Titre', text: 'Titre de la présentation', box: [0.08, 0.26, 0.84, 0.22], sizePt: 40, bold: true, align: 'center', verticalAlign: 'bottom' },
      { key: 'subtitle-1', name: 'Sous-titre', text: 'Sous-titre', box: [0.15, 0.52, 0.7, 0.12], sizePt: 20, align: 'center', color: MUTED }] },
    { key: 'title-content', name: 'Titre et contenu', zones: [TITLE,
      { key: 'body-1', name: 'Contenu', text: 'Saisissez votre texte', box: [0.05, 0.22, 0.9, 0.7], sizePt: 18 }] },
    { key: 'two-content', name: 'Deux contenus', zones: [TITLE,
      { key: 'body-1', name: 'Contenu (gauche)', text: 'Saisissez votre texte', box: [0.05, 0.22, 0.43, 0.7], sizePt: 18 },
      { key: 'body-2', name: 'Contenu (droite)', text: 'Saisissez votre texte', box: [0.52, 0.22, 0.43, 0.7], sizePt: 18 }] },
    { key: 'comparison', name: 'Comparaison', zones: [TITLE,
      { key: 'body-1', name: 'En-tête (gauche)', text: 'En-tête', box: [0.05, 0.21, 0.43, 0.08], sizePt: 20, bold: true, verticalAlign: 'bottom' },
      { key: 'body-2', name: 'Contenu (gauche)', text: 'Saisissez votre texte', box: [0.05, 0.31, 0.43, 0.61], sizePt: 16 },
      { key: 'body-3', name: 'En-tête (droite)', text: 'En-tête', box: [0.52, 0.21, 0.43, 0.08], sizePt: 20, bold: true, verticalAlign: 'bottom' },
      { key: 'body-4', name: 'Contenu (droite)', text: 'Saisissez votre texte', box: [0.52, 0.31, 0.43, 0.61], sizePt: 16 }] },
    { key: 'title-only', name: 'Titre seul', zones: [TITLE] },
    { key: 'section', name: 'En-tête de section', zones: [
      { key: 'title-0', name: 'Titre de la section', text: 'Titre de la section', box: [0.08, 0.34, 0.84, 0.18], sizePt: 36, bold: true, verticalAlign: 'bottom' },
      { key: 'body-1', name: 'Description', text: 'Description de la section', box: [0.08, 0.54, 0.84, 0.1], sizePt: 18, color: MUTED }] }
  ];
  var MAX_DECORS = 24;   // décors différents proposés au plus

  function findLayout(key) { return LAYOUTS.filter(function (l) { return l.key === key; })[0] || null; }

  function isLinked(e) { return (e.bindings || []).some(function (b) { return b && b.seriesId; }); }
  /** Ancienne slide (avant le contrat v1.4) : ni disposition ni marqueur de décor. */
  function isLegacySlide(slide) {
    return !Object.prototype.hasOwnProperty.call(slide, 'layoutId') && !slide.elements.some(function (e) { return Object.prototype.hasOwnProperty.call(e, 'decor'); });
  }
  /**
   * Décor d'une slide, dans l'ordre de superposition : éléments marqués decor ; ancienne slide : éléments verrouillés
   * non reliés à une série (un objet verrouillé par l'utilisateur sur une slide v1.4 n'est jamais pris pour du décor).
   */
  function decorElements(slide) {
    if (!isLegacySlide(slide)) return slide.elements.filter(function (e) { return e.decor === true; });
    return slide.elements.filter(function (e) { return e.locked === true && !isLinked(e); });
  }
  /**
   * Empreinte d'un décor, pour regrouper les slides d'un même masque : fond, puis type, nom et position de chaque
   * élément. Le contenu n'en fait pas partie : l'import fige le numéro de page en texte (« 23 », « 24 ») et extrait
   * les images recadrées slide par slide. Le décor inséré reste celui, exact, de la slide représentante (aperçu).
   */
  function decorSignature(slide) {
    var r = function (v) { return Math.round(v * 1000) / 1000; };
    return JSON.stringify([slide.background, decorElements(slide).map(function (e) {
      var l = e.layout || {};
      return [e.kind, e.name, r(l.x), r(l.y), r(l.width), r(l.height), r(l.rotation || 0)];
    })]);
  }
  /**
   * Décors différents de la présentation (slides avec au moins un élément de décor), dans l'ordre des slides.
   * Chaque décor est représenté par sa première slide, ou par `preferSlideId` si elle en fait partie.
   */
  function presentationDecors(project, preferSlideId) {
    var seen = {}, list = [];
    project.slides.forEach(function (s, i) {
      if (!decorElements(s).length) return;
      var sig = decorSignature(s), d = seen[sig];
      if (d) {
        d.slideCount += 1;
        if (s.slideId === preferSlideId) { d.slideId = s.slideId; d.index = i; d.name = s.name; d.elementCount = decorElements(s).length; }
        return;
      }
      if (list.length >= MAX_DECORS) return;
      seen[sig] = { slideId: s.slideId, index: i, name: s.name, slideCount: 1, elementCount: decorElements(s).length };
      list.push(seen[sig]);
    });
    return list;
  }
  /** Décor de la liste auquel appartient une slide (représenté par cette slide) ; null si elle n'a pas de décor. */
  function decorOf(project, slideId) {
    var f = U.findSlide(project, slideId);
    if (!f || !decorElements(f.slide).length) return null;
    return presentationDecors(project, slideId).filter(function (d) { return d.slideId === slideId; })[0] || null;
  }


  /**
   * Nouvelle slide (non insérée) d'après une disposition Trame (`layoutKey`) : décor de la slide `decorSlideId`
   * (null = aucun, fond blanc), zones rattachées aux emplacements. Renvoie aussi la disposition à enregistrer dans la
   * présentation si elle n'y est pas encore (`layoutIsNew`). Nouvelles identités ; la slide source n'est pas modifiée.
   */
  function layoutSlide(project, layoutKey, decorSlideId) {
    var ST = DM.workspace.slideStructure;
    if (!findLayout(layoutKey)) return fail('Disposition inconnue : ' + layoutKey + '.');
    if (decorSlideId) {
      var f = U.findSlide(project, decorSlideId);
      if (!f) return fail('Slide du décor introuvable.');
      if (!decorElements(f.slide).length) return fail('Cette slide n\'a pas de décor.');
    }
    var t = ST.trameLayout(project, layoutKey);
    if (!t.ok) return t;
    var s = ST.slideFromLayout(project, t.value.layout, { decorSlideId: decorSlideId || null });
    if (!s.ok) return s;
    return ok({ slide: s.value, layout: t.value.layout, layoutIsNew: t.value.isNew,
                decorCount: s.value.elements.filter(function (e) { return e.decor === true; }).length });
  }
  /** Nouvelle slide d'après une disposition de la présentation (importée ou Trame déjà enregistrée). */
  function projectLayoutSlide(project, layoutId, decorSlideId) {
    var ST = DM.workspace.slideStructure, L = ST.findLayout(project, layoutId);
    if (!L) return fail('Disposition introuvable : elle n\'existe plus dans cette présentation.');
    var s = ST.slideFromLayout(project, L, { decorSlideId: L.origin === 'trame' ? decorSlideId || null : null });
    if (!s.ok) return s;
    return ok({ slide: s.value, layout: L, layoutIsNew: false, decorCount: s.value.elements.filter(function (e) { return e.decor === true; }).length });
  }

  function radio(name, value, checked) {
    var r = el('input');
    r.type = 'radio';
    r.name = name;
    r.value = value;
    r.checked = !!checked;
    return r;
  }

  /**
   * Dialogue des dispositions, aperçus fidèles (slide candidate rendue).
   * - mode 'new' (défaut) : nouvelle slide ; dispositions de la présentation (PowerPoint, avec leur décor), puis
   *   dispositions Trame avec le décor choisi. cfg.insert(slide, info) → Result.
   * - mode 'apply' : disposition appliquée à la slide active (et au groupe sélectionné) ; l'aperçu montre la slide
   *   active après application. cfg.apply({ layoutId } | { trameKey }) → Result.
   * cfg : { container, icon, project, activeSlideId, renderSlide(slide) → Node, mode, onClose() }.
   * Double-clic ou Entrée sur une disposition : validation directe ; Échap ferme sans rien modifier.
   */
  function openLayouts(cfg) {
    var ST = DM.workspace.slideStructure;
    var p = cfg.project, apply = cfg.mode === 'apply';
    var decors = presentationDecors(p, cfg.activeSlideId), current = decorOf(p, cfg.activeSlideId);
    var active = U.findSlide(p, cfg.activeSlideId);
    var pptx = (Array.isArray(p.layouts) ? p.layouts : []).filter(function (l) { return l.origin === 'pptx'; });
    var activeLayout = active && ST.findLayout(p, active.slide.layoutId);
    var state = { decor: current ? current.slideId : '', layout: 'title-content' };
    if (activeLayout && activeLayout.origin === 'pptx') state.layout = 'lay:' + activeLayout.layoutId;
    else if (activeLayout) state.layout = (LAYOUTS.filter(function (b) { return b.name === activeLayout.name; })[0] || { key: 'title-content' }).key;
    var overlay = el('div', 'dm-workspace-overlay');
    var box = el('div', 'dm-workspace-dialog dm-workspace-dialog--sheet dm-slide-layouts');
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-labelledby', 'dm-slide-layouts-title');
    var head = el('div', 'dm-workspace-dialog__head');
    var ic = el('span', 'dm-workspace-dialog__icon');
    if (cfg.icon) ic.appendChild(cfg.icon);
    head.appendChild(ic);
    var h = el('h2', 'dm-workspace-dialog__title', apply ? 'Appliquer une disposition' : 'Nouvelle slide — disposition');
    h.id = 'dm-slide-layouts-title';
    head.appendChild(h);
    box.appendChild(head);
    var body = el('div', 'dm-workspace-sheet');
    body.appendChild(el('p', 'dm-workspace-sheet__hint', apply
      ? 'La disposition replace les zones rattachées à ses emplacements et rétablit son décor. Le texte, les images et les ' +
        'liaisons aux données sont conservés ; les objets ajoutés à la main ne bougent pas. Ctrl+Z annule.'
      : 'Choisissez une disposition. Celles de la présentation reprennent son masque PowerPoint (décor et emplacements) ; ' +
        'les dispositions Trame utilisent le décor choisi. La slide est insérée après la slide active.'));
    var projectList = el('ul', 'dm-slide-reuse__grid dm-slide-layouts__project');
    projectList.setAttribute('role', 'radiogroup');
    projectList.setAttribute('aria-label', 'Dispositions de la présentation');
    var decorList = el('ul', 'dm-slide-reuse__grid dm-slide-layouts__decors');
    decorList.setAttribute('role', 'radiogroup');
    decorList.setAttribute('aria-label', 'Décor');
    var layoutList = el('ul', 'dm-slide-reuse__grid dm-slide-layouts__grid');
    layoutList.setAttribute('role', 'radiogroup');
    layoutList.setAttribute('aria-label', 'Dispositions Trame');
    if (pptx.length) {
      body.appendChild(el('h3', 'dm-slide-layouts__heading', 'Dispositions de la présentation (' + pptx.length + ')'));
      body.appendChild(projectList);
    }
    if (!apply) {
      body.appendChild(el('h3', 'dm-slide-layouts__heading', 'Décor des dispositions Trame' + (decors.length ? ' (' + plural(decors.length, 'décor dans cette présentation', 'décors dans cette présentation') + ')' : '')));
      body.appendChild(decorList);
    }
    body.appendChild(el('h3', 'dm-slide-layouts__heading', 'Dispositions Trame'));
    body.appendChild(layoutList);
    var status = el('p', 'dm-slide-reuse__status');
    status.setAttribute('role', 'status');
    body.appendChild(status);
    box.appendChild(body);
    var foot = el('div', 'dm-workspace-dialog__foot');
    var cancel = el('button', 'dm-ui-btn', 'Annuler');
    cancel.type = 'button';
    var go = el('button', 'dm-ui-btn dm-ui-btn--primary', apply ? 'Appliquer' : 'Insérer la slide');
    go.type = 'button';
    foot.appendChild(cancel);
    foot.appendChild(go);
    box.appendChild(foot);
    overlay.appendChild(box);
    cfg.container.appendChild(overlay);

    var closed = false, scale = function (w) { return w / U.slideSize(p).widthPt; };
    function close() {
      if (closed) return;
      closed = true;
      document.removeEventListener('keydown', onKey, true);
      if (overlay.parentNode) overlay.parentNode.removeChild(overlay);
      cfg.onClose();
    }
    function error(message) { status.textContent = message; status.className = 'dm-slide-reuse__status dm-slide-reuse__status--error'; }
    /** Slide candidate pour un choix : { slide, layout, layoutIsNew } (nouvelle slide ou slide active après application). */
    function candidate(choice) {
      var isProject = choice.indexOf('lay:') === 0;
      if (!apply) return isProject ? projectLayoutSlide(p, choice.slice(4), null) : layoutSlide(p, choice, state.decor || null);
      if (!active) return fail('Slide introuvable.');
      var q = p, lid;
      if (isProject) lid = choice.slice(4);
      else {
        var t = ST.trameLayout(p, choice);
        if (!t.ok) return t;
        lid = t.value.layout.layoutId;
        if (t.value.isNew) { q = U.clone(p); q.layouts = (Array.isArray(q.layouts) ? q.layouts : []).concat(t.value.layout); }
      }
      var r = ST.applyLayout(q, active.slide.slideId, lid);
      return r.ok ? ok({ slide: r.value.slide, layout: ST.findLayout(q, lid), report: r.value.report }) : r;
    }
    function validate() {
      var choice = state.layout, isProject = choice.indexOf('lay:') === 0;
      var res;
      if (apply) res = cfg.apply(isProject ? { layoutId: choice.slice(4) } : { trameKey: choice });
      else {
        var r = candidate(choice);
        if (!r.ok) { error(r.message); return; }
        var decor = state.decor ? decors.filter(function (d) { return d.slideId === state.decor; })[0] : null;
        res = cfg.insert(r.value.slide, { layout: r.value.layout, layoutIsNew: r.value.layoutIsNew, decor: isProject ? null : decor, decorCount: r.value.decorCount });
      }
      if (res && res.ok) close();
      else error((res && (res.message || (res.error && res.error.message))) || (apply ? 'Application refusée.' : 'Insertion refusée.'));
    }
    function option(list, name, value, checked, frameW, slide, caption, title) {
      var li = el('li', 'dm-slide-reuse__item' + (checked ? ' dm-slide-reuse__item--on' : ''));
      var r = radio(name, value, checked);
      r.id = name + '-' + (value || 'aucun').replace(/[^A-Za-z0-9_-]/g, '_');
      var lab = el('label', 'dm-slide-reuse__pick');
      lab.htmlFor = r.id;
      if (title) lab.title = title;
      var frame = el('div', 'dm-slide-reuse__frame');
      frame.style.width = frameW + 'px';
      frame.style.setProperty('--dm-workspace-scale', String(scale(frameW)));
      frame.appendChild(cfg.renderSlide(slide));
      lab.appendChild(frame);
      lab.appendChild(el('span', 'dm-slide-reuse__name', caption));
      li.appendChild(r);
      li.appendChild(lab);
      list.appendChild(li);
      return r;
    }
    function addChoice(list, value, caption, keepFocus) {
      var r = candidate(value);
      if (!r.ok) return;
      var input = option(list, 'dm-slide-layout', value, value === state.layout, 168, r.value.slide, caption,
        caption + ' — double-clic pour ' + (apply ? 'appliquer' : 'insérer'));
      input.addEventListener('change', function () { state.layout = value; renderLayouts(true); });
      input.closest('li').addEventListener('dblclick', function () { state.layout = value; validate(); });
      if (keepFocus && value === state.layout) input.focus();
    }
    function renderLayouts(keepFocus) {
      projectList.textContent = '';
      layoutList.textContent = '';
      pptx.forEach(function (l) {
        var uses = p.slides.filter(function (s) { return s.layoutId === l.layoutId; }).length;
        addChoice(projectList, 'lay:' + l.layoutId, l.name + (uses ? ' (' + plural(uses, 'slide', 'slides') + ')' : ''), keepFocus);
      });
      LAYOUTS.forEach(function (l) { addChoice(layoutList, l.key, l.name, keepFocus); });
      status.textContent = '';
    }
    function renderDecors() {
      decorList.textContent = '';
      var none = option(decorList, 'dm-slide-decor', '', !state.decor, 120, U.createBlankSlide(), 'Aucun (fond blanc)');
      none.addEventListener('change', function () { state.decor = ''; renderDecors(); renderLayouts(false); none.focus(); });
      decors.forEach(function (d) {
        var src = U.findSlide(p, d.slideId).slide;
        var preview = { slideId: src.slideId, name: null, background: src.background, elements: decorElements(src) };
        var caption = 'Slide ' + (d.index + 1) + (d.name ? ' — ' + d.name : '') + (d.slideCount > 1 ? ' (' + d.slideCount + ' slides)' : '');
        var r = option(decorList, 'dm-slide-decor', d.slideId, state.decor === d.slideId, 120, preview, caption,
          plural(d.elementCount, 'élément de décor', 'éléments de décor') + ', comme la slide ' + (d.index + 1) + (d.slideCount > 1 ? ' et ' + (d.slideCount - 1) + ' autre(s)' : ''));
        r.addEventListener('change', function () { state.decor = d.slideId; renderDecors(); renderLayouts(false); r.focus(); });
      });
    }
    function onKey(e) {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); return; }
      if (e.key === 'Enter' && e.target && e.target.name === 'dm-slide-layout') { e.preventDefault(); e.stopPropagation(); validate(); return; }
      e.stopPropagation();   // les raccourcis du Workspace ne s'appliquent pas derrière le dialogue
    }
    cancel.addEventListener('click', close);
    go.addEventListener('click', validate);
    overlay.addEventListener('pointerdown', function (e) { if (e.target === overlay) close(); });
    document.addEventListener('keydown', onKey, true);
    if (!apply) renderDecors();
    renderLayouts(true);
    return { close: close };
  }

  DM.workspace.slideOps = Object.freeze({
    CLIP_KIND: CLIP_KIND, MAX_SLIDES: MAX_SLIDES,
    LAYOUTS: LAYOUTS, decorElements: decorElements, decorSignature: decorSignature, presentationDecors: presentationDecors,
    decorOf: decorOf, layoutSlide: layoutSlide, projectLayoutSlide: projectLayoutSlide, openLayouts: openLayouts, isLegacySlide: isLegacySlide,
    hiddenAtImport: hiddenAtImport, hiddenNotice: hiddenNotice,
    normalizeName: normalizeName, normalizeBackground: normalizeBackground, normalizeNotes: normalizeNotes,
    orderIds: orderIds, rangeIds: rangeIds, summary: summary,
    duplicateSlides: duplicateSlides, removeSlides: removeSlides, moveSlides: moveSlides,
    stepTarget: stepTarget, dropTarget: dropTarget, applyOrder: applyOrder,
    sizeLabel: sizeLabel, sameSize: sameSize, sizeMismatch: sizeMismatch,
    sourceKey: sourceKey, makePayload: makePayload, isPayload: isPayload, plainText: plainText,
    prepareIncoming: prepareIncoming, trameSource: trameSource, openReuse: openReuse
  });
})(window.DeckMaker = window.DeckMaker || {});
