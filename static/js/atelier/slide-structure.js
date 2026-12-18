/* ============================================================================
   Deck Maker — Structure de la présentation (T05.28, contrat poc-2 v1.4)
   Sections, slides masquées, dispositions persistantes (layouts / layoutId / placeholderKey), décor et numéros de
   page. Fonctions PURES : le Workspace les applique dans un seul commit (une entrée d'annulation par commande).

   Règles :
   - Sections : une section va de sa slide de départ à la slide qui précède la section suivante ; la première commence
     à la première slide. Après toute modification de l'ordre ou de l'ensemble des slides, l'appartenance est
     recalculée (normalizeDraft) : les slides qui gardent leur place restent dans leur section, les slides insérées ou
     déplacées rejoignent la section de leur point d'arrivée ; une section vidée est retirée et annoncée.
   - Dispositions : appliquer ou réinitialiser une disposition ne modifie que la position et le style des éléments
     rattachés à un emplacement (placeholderKey) et le décor de la disposition (decor: true). Le contenu, les liaisons
     et les identifiants des éléments existants ne changent jamais ; un emplacement supprimé est recréé ; un objet
     ajouté à la main n'est jamais modifié ni supprimé.
   Publie : DeckMaker.workspace.slideStructure.
   ========================================================================== */
(function (DM) {
  'use strict';
  var C = DM.contracts, U = DM.utils;
  DM.workspace = DM.workspace || {};

  function ok(value) { return { ok: true, value: value }; }
  function fail(message) { return { ok: false, message: message }; }
  function own(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
  function ids(project) { return project.slides.map(function (s) { return s.slideId; }); }

  /** Nom saisi → nom valide (une ligne, 1 à 120 caractères) ou refus motivé. */
  function normalizeName(raw, fallback) {
    var s = String(raw === null || raw === undefined ? '' : raw).replace(/[\u0000-\u001F\u007F]+/g, ' ').replace(/ +/g, ' ').trim();
    if (!s && fallback) s = fallback;
    if (!s) return fail('Nom vide : saisissez un nom.');
    if (s.length > U.STRUCTURE.NAME_MAX) return fail('Nom trop long : ' + U.STRUCTURE.NAME_MAX + ' caractères au plus.');
    return ok(s);
  }

  /* --- Sections ------------------------------------------------------------------------------------- */

  function hasSections(project) { return Array.isArray(project.sections) && project.sections.length > 0; }

  /** { slideId: sectionId } d'après l'ordre des slides ; null sans section. */
  function membership(project) {
    if (!hasSections(project)) return null;
    var starts = {}, map = {}, current = null;
    project.sections.forEach(function (s) { starts[s.startSlideId] = s.sectionId; });
    project.slides.forEach(function (s) {
      if (own(starts, s.slideId)) current = starts[s.slideId];
      map[s.slideId] = current || project.sections[0].sectionId;
    });
    return map;
  }

  /** Sections dans l'ordre, avec leurs slides : [{ section, start, slideIds }]. */
  function sectionsView(project) {
    var m = membership(project);
    if (!m) return [];
    return project.sections.map(function (s) {
      var list = project.slides.filter(function (x) { return m[x.slideId] === s.sectionId; }).map(function (x) { return x.slideId; });
      return { section: s, start: U.findSlide(project, s.startSlideId).index, slideIds: list };
    });
  }

  /**
   * Sections après une modification des slides (pure). before : projet avant ; draft : slides après.
   * opts.moved : slides déplacées ; opts.joinSlideId : slide (d'avant) dont elles rejoignent la section.
   * Renvoie { sections | null (aucune), removed: [noms des sections vidées] }.
   */
  function reassign(before, draft, opts) {
    var old = membership(before);
    if (!old) return { sections: null, removed: [] };
    var o = opts || {}, moved = {}, assigned = {}, order = ids(draft);
    (o.moved || []).forEach(function (id) { moved[id] = true; });
    var join = o.joinSlideId && own(old, o.joinSlideId) ? old[o.joinSlideId] : null;
    order.forEach(function (id) { if (!moved[id] && own(old, id)) assigned[id] = old[id]; });
    var firstKnown = null;
    order.some(function (id) { if (assigned[id]) { firstKnown = assigned[id]; return true; } return false; });
    var prev = null;
    order.forEach(function (id) {
      if (!assigned[id]) assigned[id] = join || prev || firstKnown || before.sections[0].sectionId;
      prev = assigned[id];
    });
    // blocs contigus : une section déjà quittée ne reprend pas plus loin (la slide rejoint la section qui précède)
    var closed = {}, last = null;
    order.forEach(function (id) {
      var s = assigned[id];
      if (s !== last) {
        if (closed[s]) s = assigned[id] = last;
        else if (last) closed[last] = true;
      }
      last = s;
    });
    var firstOf = {};
    order.forEach(function (id) { if (!own(firstOf, assigned[id])) firstOf[assigned[id]] = id; });
    var removed = [], kept = [];
    before.sections.forEach(function (s) {
      if (own(firstOf, s.sectionId)) kept.push({ sectionId: s.sectionId, name: s.name, startSlideId: firstOf[s.sectionId] });
      else removed.push(s.name);
    });
    var rank = {};
    order.forEach(function (id, i) { rank[id] = i; });
    kept.sort(function (a, b) { return rank[a.startSlideId] - rank[b.startSlideId]; });
    return { sections: kept.length ? kept : null, removed: removed };
  }

  /** Nouvelle section commençant à la slide slideId (« Section par défaut » à la slide 1 si c'est la première). */
  function addSection(project, slideId, rawName) {
    var f = U.findSlide(project, slideId);
    if (!f) return fail('Slide introuvable.');
    var n = normalizeName(rawName, 'Section sans titre');
    if (!n.ok) return n;
    var list = hasSections(project) ? U.clone(project.sections) : [];
    if (list.some(function (s) { return s.startSlideId === slideId; })) return fail('Une section commence déjà à cette slide.');
    var created = { sectionId: U.createId('section'), name: n.value, startSlideId: slideId };
    var defaultAdded = false;
    if (!list.length && f.index > 0) {
      list.push({ sectionId: U.createId('section'), name: 'Section par défaut', startSlideId: project.slides[0].slideId });
      defaultAdded = true;
    }
    list.push(created);
    var rank = {};
    project.slides.forEach(function (s, i) { rank[s.slideId] = i; });
    list.sort(function (a, b) { return rank[a.startSlideId] - rank[b.startSlideId]; });
    return ok({ sections: list, section: created, defaultAdded: defaultAdded });
  }

  function renameSection(project, sectionId, rawName) {
    var n = normalizeName(rawName);
    if (!n.ok) return n;
    if (!hasSections(project) || !project.sections.some(function (s) { return s.sectionId === sectionId; })) return fail('Section introuvable.');
    return ok(project.sections.map(function (s) { return s.sectionId === sectionId ? { sectionId: s.sectionId, name: n.value, startSlideId: s.startSlideId } : U.clone(s); }));
  }

  /** Retire la section SANS ses slides : elles rejoignent la section précédente (la suivante pour la première). */
  function removeSection(project, sectionId) {
    var view = sectionsView(project);
    var i = view.map(function (v) { return v.section.sectionId; }).indexOf(sectionId);
    if (i === -1) return fail('Section introuvable.');
    var list = view.map(function (v) { return U.clone(v.section); });
    if (i === 0 && list.length > 1) list[1].startSlideId = list[0].startSlideId;   // la suivante commence à la slide 1
    list.splice(i, 1);
    return ok({ sections: list.length ? list : null, slideIds: view[i].slideIds });
  }

  /** Déplace une section entière (ses slides en bloc) d'un cran : nouvel ordre des slides, sections inchangées. */
  function moveSection(project, sectionId, delta) {
    var view = sectionsView(project);
    var i = view.map(function (v) { return v.section.sectionId; }).indexOf(sectionId), j = i + delta;
    if (i === -1) return fail('Section introuvable.');
    if (j < 0 || j >= view.length) return fail(delta < 0 ? 'Déjà la première section.' : 'Déjà la dernière section.');
    var blocks = view.slice();
    var tmp = blocks[i]; blocks[i] = blocks[j]; blocks[j] = tmp;
    var order = [];
    blocks.forEach(function (b) { order = order.concat(b.slideIds); });
    return ok({ order: order, sections: blocks.map(function (b) { return { sectionId: b.section.sectionId, name: b.section.name, startSlideId: b.slideIds[0] }; }) });
  }

  /* --- Dispositions ---------------------------------------------------------------------------------- */

  var FAMILY = { title: 'title', subtitle: 'subtitle', body: 'body', object: 'body', picture: 'picture', chart: 'chart',
                 table: 'table', date: 'date', footer: 'footer', slidenum: 'slidenum', media: 'media' };
  var LABELS = { title: 'Titre', subtitle: 'Sous-titre', body: 'Contenu', object: 'Contenu', picture: 'Image', chart: 'Graphique',
                 table: 'Tableau', date: 'Date', footer: 'Pied de page', slidenum: 'Numéro de slide', media: 'Média' };
  var CREATABLE = { title: true, subtitle: true, body: true, object: true };   // recréés vides (consigne) s'ils manquent

  function nature(key) { return String(key || '').split('-')[0]; }
  function family(key) { return FAMILY[nature(key)] || nature(key); }
  function layoutsOf(project) { return Array.isArray(project.layouts) ? project.layouts : []; }
  function findLayout(project, layoutId) { return layoutsOf(project).filter(function (l) { return l.layoutId === layoutId; })[0] || null; }
  function compatible(place, el) { return place.kind === 'object' || el.kind === 'text'; }
  function isDecor(el) { return el.decor === true; }

  /** Empreinte d'une disposition sans identifiants (deux présentations : même disposition ?). */
  function layoutSignature(layout) {
    return JSON.stringify([layout.origin, layout.name, layout.background, layout.placeholders, layout.decor],
      function (k, v) { return k === 'elementId' || k === 'bindingId' || k === 'layoutId' ? undefined : v; });
  }

  /** Nom d'un élément créé depuis un emplacement : nom de la zone Trame, sinon libellé du type (« Titre », « Contenu »). */
  function placeholderName(layout, place) {
    var SO = DM.workspace.slideOps;
    if (layout.origin === 'trame' && SO) {
      var b = SO.LAYOUTS.filter(function (x) { return x.name === layout.name; })[0];
      var z = b && b.zones.filter(function (x) { return x.key === place.placeholderKey; })[0];
      if (z) return z.name;
    }
    return LABELS[nature(place.placeholderKey)] || 'Zone';
  }

  /** Zone de texte d'un emplacement : position et style prévus, consigne comme texte, rattachée par placeholderKey. */
  function elementFromPlaceholder(layout, place) {
    var text = place.prompt || placeholderName(layout, place);
    var e = U.createElement('text', { name: placeholderName(layout, place), layout: U.clone(place.layout), content: { text: text } });
    Object.keys(place.style || {}).forEach(function (k) { e.style[k] = place.style[k]; });
    e.placeholderKey = place.placeholderKey;
    return e;
  }

  function copyDecor(list) {
    var ids = {};
    var out = list.map(function (el) { var c = U.duplicateElement(el).element; ids[el.elementId] = c.elementId; c.decor = true; return c; });
    // T05.22 × T05.28 : un connecteur du décor reste relié aux COPIES des objets du décor (duplicateElement, qui copie un
    // élément seul, le détacherait) ; une extrémité vers un objet hors du décor est détachée, jamais orpheline
    out.forEach(function (c, i) {
      if (!U.shapes.isConnector(list[i])) return;
      c.content.connector = U.clone(list[i].content.connector);
      U.shapes.remapConnector(c, ids);
    });
    return out;
  }
  function decorKey(list) {
    return JSON.stringify(list, function (k, v) { return k === 'elementId' || k === 'bindingId' ? undefined : v; });
  }

  /**
   * Applique la disposition layoutId à la slide (pure) ; opts.reset : réinitialisation (même disposition).
   * Renvoie { slide, report: { repositioned, restyled, created: [noms], unlinked: [noms], decorReplaced, decorAdded } }.
   */
  function applyLayout(project, slideId, layoutId, opts) {
    var o = opts || {};
    var f = U.findSlide(project, slideId);
    if (!f) return fail('Slide introuvable.');
    var L = findLayout(project, layoutId);
    if (!L) return fail('Disposition introuvable : elle n\'existe plus dans cette présentation.');
    var before = findLayout(project, f.slide.layoutId);
    var S = U.clone(f.slide);
    var report = { repositioned: 0, restyled: 0, created: [], unlinked: [], decorReplaced: 0, decorAdded: 0 };
    var keyed = S.elements.filter(function (e) { return own(e, 'placeholderKey'); });
    var used = {}, pairs = [];
    L.placeholders.forEach(function (p) {
      var e = keyed.filter(function (x) { return !used[x.elementId] && x.placeholderKey === p.placeholderKey && compatible(p, x); })[0];
      if (e) { used[e.elementId] = true; pairs.push([p, e]); }
    });
    if (!o.reset) {   // autre disposition : rattachement par rôle (titre → titre, contenu → contenu…), dans l'ordre
      L.placeholders.forEach(function (p) {
        if (pairs.some(function (x) { return x[0] === p; })) return;
        var e = keyed.filter(function (x) { return !used[x.elementId] && family(x.placeholderKey) === family(p.placeholderKey) && compatible(p, x); })[0];
        if (e) { used[e.elementId] = true; pairs.push([p, e]); }
      });
    }
    pairs.forEach(function (pe) {
      var p = pe[0], e = pe[1];
      e.placeholderKey = p.placeholderKey;
      if (JSON.stringify(e.layout) !== JSON.stringify(p.layout)) { e.layout = U.clone(p.layout); report.repositioned += 1; }
      if (e.kind === 'text') {
        var changed = false;
        Object.keys(p.style || {}).forEach(function (k) { if (JSON.stringify(e.style[k]) !== JSON.stringify(p.style[k])) { e.style[k] = U.clone(p.style[k]); changed = true; } });
        if (changed) report.restyled += 1;
      }
    });
    keyed.forEach(function (e) {
      if (used[e.elementId]) return;
      delete e.placeholderKey;   // gardé tel quel, simplement détaché de la disposition
      report.unlinked.push(e.name || e.kind);
    });
    L.placeholders.forEach(function (p) {
      if (pairs.some(function (x) { return x[0] === p; }) || !CREATABLE[nature(p.placeholderKey)]) return;
      var z = elementFromPlaceholder(L, p);
      S.elements.push(z);
      report.created.push(z.name);
    });
    if (L.origin === 'pptx') {   // décor de la disposition : rétabli s'il diffère, ajouté s'il manque
      var mine = S.elements.filter(isDecor);
      if (decorKey(mine) !== decorKey(L.decor)) {
        report.decorReplaced = mine.length;
        report.decorAdded = L.decor.length;
        S.elements = copyDecor(L.decor).concat(S.elements.filter(function (e) { return !isDecor(e); }));
      }
      if (!o.reset && L.background && (!before || S.background === before.background)) S.background = L.background;
    }
    S.layoutId = L.layoutId;
    return ok({ slide: S, report: report });
  }

  /** Nouvelle slide (non insérée) d'après une disposition ; décor de la disposition, ou de decorSlideId (dispositions Trame). */
  function slideFromLayout(project, layout, opts) {
    var o = opts || {};
    var S = U.createBlankSlide();
    S.layoutId = layout.layoutId;
    if (layout.origin === 'pptx') {
      S.background = layout.background || '#FFFFFF';
      S.elements = copyDecor(layout.decor);
    } else if (o.decorSlideId) {
      var f = U.findSlide(project, o.decorSlideId);
      if (!f) return fail('Slide du décor introuvable.');
      var SO = DM.workspace.slideOps;
      S.background = f.slide.background;
      S.elements = copyDecor(SO.decorElements(f.slide));
    }
    layout.placeholders.forEach(function (p) { if (CREATABLE[nature(p.placeholderKey)]) S.elements.push(elementFromPlaceholder(layout, p)); });
    return ok(S);
  }

  /** Disposition Trame (vierge, titre…) de la présentation, ou à créer : { layout, isNew }. */
  function trameLayout(project, key) {
    var SO = DM.workspace.slideOps;
    var b = SO.LAYOUTS.filter(function (x) { return x.key === key; })[0];
    if (!b) return fail('Disposition inconnue : ' + key + '.');
    var found = layoutsOf(project).filter(function (l) { return l.origin === 'trame' && l.name === b.name; })[0];
    if (found) return ok({ layout: found, isNew: false });
    return ok({ isNew: true, layout: {
      layoutId: U.createId('layout'), name: b.name, origin: 'trame', background: null, decor: [],
      placeholders: b.zones.map(function (z) {
        var st = { fontSizePt: z.sizePt };
        if (z.bold) st.bold = true;
        if (z.align) st.align = z.align;
        if (z.verticalAlign) st.verticalAlign = z.verticalAlign;
        if (z.color) st.color = z.color;
        return { placeholderKey: z.key, kind: 'text', layout: { x: z.box[0], y: z.box[1], width: z.box[2], height: z.box[3], rotation: 0 }, style: st, prompt: z.text };
      })
    } });
  }

  /**
   * Slides venues d'une autre présentation (collage, réutilisation) : leurs dispositions sont rattachées à une
   * disposition identique de la cible, sinon copiées (nouvel identifiant, décor à nouvelles identités). Disposition
   * absente de la charge : la slide est détachée (layoutId et placeholderKey retirés, signalé). Modifie `slides`.
   * Renvoie { layouts: [à ajouter], added, detached }.
   */
  function adoptLayouts(targetProject, sourceLayouts, slides) {
    var target = layoutsOf(targetProject), toAdd = [], map = {}, detached = 0;
    var bySig = {};
    target.forEach(function (l) { bySig[layoutSignature(l)] = l.layoutId; });
    (Array.isArray(sourceLayouts) ? sourceLayouts : []).forEach(function (l) {
      if (!l || typeof l.layoutId !== 'string') return;
      var sig = layoutSignature(l);
      if (own(bySig, sig)) { map[l.layoutId] = bySig[sig]; return; }
      var copy = U.clone(l);
      copy.layoutId = U.createId('layout');
      copy.decor = copyDecor(l.decor || []);
      toAdd.push(copy);
      bySig[sig] = map[l.layoutId] = copy.layoutId;
    });
    var all = target.concat(toAdd);
    slides.forEach(function (s) {
      var lid = own(s, 'layoutId') ? map[s.layoutId] : undefined;
      var L = lid && all.filter(function (l) { return l.layoutId === lid; })[0];
      if (own(s, 'layoutId') && !L) { delete s.layoutId; detached += 1; }
      else if (L) s.layoutId = lid;
      var keys = {};
      (L ? L.placeholders : []).forEach(function (p) { keys[p.placeholderKey] = p; });
      var seen = {};
      s.elements.forEach(function (e) {
        if (!own(e, 'placeholderKey')) return;
        var p = keys[e.placeholderKey];
        if (!p || seen[e.placeholderKey] || !compatible(p, e) || isDecor(e)) delete e.placeholderKey;
        else seen[e.placeholderKey] = true;
      });
    });
    var used = {};
    slides.forEach(function (s) { if (s.layoutId) used[s.layoutId] = true; });
    toAdd = toAdd.filter(function (l) { return used[l.layoutId]; });
    return { layouts: toAdd, added: toAdd.length, detached: detached };
  }

  /** Dispositions utilisées par des slides (pour une copie vers une autre présentation). */
  function layoutsFor(project, slides) {
    var want = {};
    slides.forEach(function (s) { if (s.layoutId) want[s.layoutId] = true; });
    return layoutsOf(project).filter(function (l) { return want[l.layoutId]; }).map(U.clone);
  }

  /* --- Normalisation avant chaque enregistrement dans l'historique ----------------------------------- */

  function simpleText(e) {
    var ps = e.content && e.content.paragraphs;
    return Array.isArray(ps) && ps.length === 1 && Array.isArray(ps[0].runs) && ps[0].runs.length === 1;
  }

  /**
   * Après la modification `draft` de `before` (en place sur draft) :
   * 1. élément nouveau sur une slide existante (collé, dupliqué, inséré) : placeholderKey et decor retirés, c'est un
   *    objet de l'utilisateur (sauf opts.keepMarkers : commande de disposition) ;
   * 2. sections recalculées si l'ordre ou l'ensemble des slides a changé (sauf opts.sections === 'explicit') ;
   * 3. zones « numéro de slide » (slideNumber) mises au numéro de leur slide.
   * Renvoie { removedSections: [noms] }.
   */
  function normalizeDraft(before, draft, opts) {
    var o = opts || {}, out = { removedSections: [] };
    if (!o.keepMarkers) {
      var oldSlides = {}, oldEls = {};
      before.slides.forEach(function (s) { oldSlides[s.slideId] = true; s.elements.forEach(function (e) { oldEls[e.elementId] = true; }); });
      draft.slides.forEach(function (s) {
        if (!oldSlides[s.slideId]) return;
        s.elements.forEach(function (e) {
          if (oldEls[e.elementId]) return;
          delete e.placeholderKey;
          delete e.decor;
        });
      });
    }
    if (o.sections !== 'explicit' && hasSections(before)) {
      var changed = ids(before).join('\n') !== ids(draft).join('\n');
      if (changed || o.moved) {
        var r = reassign(before, draft, { moved: o.moved, joinSlideId: o.joinSlideId });
        if (r.sections) draft.sections = r.sections; else delete draft.sections;
        out.removedSections = r.removed;
      }
    }
    draft.slides.forEach(function (s, i) {
      s.elements.forEach(function (e) {
        if (e.slideNumber !== true || e.kind !== 'text' || !simpleText(e)) return;
        var n = String(i + 1);
        if (e.content.text === n && e.content.paragraphs[0].runs[0].text === n) return;
        e.content.text = n;
        e.content.paragraphs[0].runs[0].text = n;
      });
    });
    return out;
  }

  DM.workspace.slideStructure = Object.freeze({
    normalizeName: normalizeName,
    hasSections: hasSections, membership: membership, sectionsView: sectionsView, reassign: reassign,
    addSection: addSection, renameSection: renameSection, removeSection: removeSection, moveSection: moveSection,
    findLayout: findLayout, layoutSignature: layoutSignature, nature: nature, family: family,
    elementFromPlaceholder: elementFromPlaceholder, applyLayout: applyLayout, slideFromLayout: slideFromLayout,
    trameLayout: trameLayout, adoptLayouts: adoptLayouts, layoutsFor: layoutsFor, normalizeDraft: normalizeDraft
  });
})(window.DeckMaker = window.DeckMaker || {});
