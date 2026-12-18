/* =============================================================================
   Trame — IMPRESSION PDF (Phase 6, P6-PDF-02)
   Dessine chaque slide d'une révision enregistrée avec le moteur PUR du Workspace (renderSlideContent, comme les
   miniatures), une page par slide au format exact de la slide, puis contrôle le rendu : images chargées, éléments non
   affichables, polices indisponibles, tableaux débordants, graphiques vides. Publie window.__trameImpression.pret
   (promesse du compte rendu lu par trame/export_pdf.py). Aucune lecture réseau autre que les ressources Trame servies.
   ========================================================================== */
(function () {
  'use strict';
  var DM = window.DeckMaker, R = DM.workspace.render, U = DM.utils;
  var donnees = JSON.parse(document.getElementById('trame-impression').textContent);
  var projet = donnees.projet, inclureMasquees = donnees.inclureMasquees === true;
  var PX_PAR_PT = 4 / 3;
  var avertissements = [], pages = [];
  function signaler(niveau, code, message, slideId, elementId) {
    avertissements.push({ niveau: niveau, code: code, message: message, slideId: slideId || null, elementId: elementId || null });
  }
  var LIBELLES = { text: 'Zone de texte', shape: 'Forme', image: 'Image', table: 'Tableau', chart: 'Graphique' };
  function nom(el) { return (LIBELLES[el.kind] || el.kind) + ' « ' + (el.name || el.elementId) + ' »'; }

  // formats de page nommés (une présentation aux orientations mixtes garde chaque page à sa taille)
  var formats = {}, feuille = document.createElement('style');
  document.head.appendChild(feuille);

  projet.slides.forEach(function (slide, i) {
    if (slide.hidden && !inclureMasquees) return;
    var taille = U.slideSize(projet, slide);
    var cle = 'p' + Math.round(taille.widthPt * 100) + 'x' + Math.round(taille.heightPt * 100);
    if (!formats[cle]) {
      formats[cle] = true;
      feuille.textContent += '@page ' + cle + ' { size: ' + taille.widthPt + 'pt ' + taille.heightPt + 'pt; margin: 0; }\n';
    }
    var page = document.createElement('section');
    page.className = 'dm-pdf-page';
    page.style.width = taille.widthPt + 'pt';
    page.style.height = taille.heightPt + 'pt';
    page.style.page = cle;
    page.setAttribute('data-slide-id', slide.slideId);
    R.setSlideSize(taille);                      // le rendu des graphiques et des tableaux dépend du format de la slide
    var contenu = R.renderSlideContent(slide, { interactive: false });
    page.appendChild(contenu);
    document.body.appendChild(page);
    pages.push({ slide: slide, rang: i + 1, noeud: contenu, taille: taille });
  });
  var masquees = projet.slides.filter(function (s) { return s.hidden; }).length;
  if (masquees) {
    signaler('info', inclureMasquees ? 'masquees-incluses' : 'masquees-exclues', masquees + ' slide(s) masquée(s) ' +
      (inclureMasquees ? 'incluse(s) dans le PDF, à leur place.' : 'non incluse(s) dans le PDF (comme l\'enregistrement PDF de PowerPoint).'));
  }
  if (!pages.length) signaler('bloquant', 'aucune-page', 'Aucune slide à imprimer.');

  function attendreImage(img) {
    if (img.complete && img.naturalWidth > 0) return Promise.resolve(true);
    return new Promise(function (ok) {
      var fin = function () { ok(img.naturalWidth > 0); };
      img.addEventListener('load', fin, { once: true });
      img.addEventListener('error', function () { ok(false); }, { once: true });
      if (img.complete) fin();
    });
  }
  /* Police réellement disponible : largeur d'un texte témoin différente des polices de repli génériques. */
  function policeDisponible(famille) {
    var c = document.createElement('canvas').getContext('2d'), t = 'mmmmmmmmmmlliWWQ@#0123', ok = false;
    ['monospace', 'serif', 'sans-serif'].forEach(function (g) {
      c.font = '72px ' + g; var base = c.measureText(t).width;
      c.font = '72px "' + famille.replace(/"/g, '') + '", ' + g;
      if (c.measureText(t).width !== base) ok = true;
    });
    return ok;
  }
  function policesDuProjet() {
    var vues = {};
    function ajouter(f) { if (typeof f === 'string' && f) vues[f] = true; }
    pages.forEach(function (p) {
      p.slide.elements.forEach(function (el) {
        var st = el.style || {};
        ajouter(st.fontFamily);
        (((el.content || {}).paragraphs) || []).forEach(function (para) { (para.runs || []).forEach(function (r) { ajouter((r.style || {}).fontFamily); }); });
        Object.keys(st.cellStyles || {}).forEach(function (rk) { Object.keys(st.cellStyles[rk] || {}).forEach(function (ck) { ajouter((st.cellStyles[rk][ck] || {}).fontFamily); }); });
      });
    });
    ajouter('Calibri');
    return Object.keys(vues);
  }

  var images = pages.map(function (p) {
    return Promise.all(Array.prototype.map.call(p.noeud.children, function (noeud, k) {
      var el = p.slide.elements[k];
      if (!el) return null;
      var corps = noeud.firstElementChild;   // repli de renderSlideContent quand un élément ne peut pas être dessiné
      if (corps && corps.classList.contains('dm-workspace-image-empty') && corps.textContent === 'Élément non affichable') {
        signaler('bloquant', 'rendu-impossible', nom(el) + ' : rendu impossible dans Trame (« Élément non affichable »).', p.slide.slideId, el.elementId);
        return null;
      }
      if (el.kind === 'image') {
        var src = (el.content || {}).src;
        if (!src) { signaler('avertissement', 'image-absente', nom(el) + ' sans fichier (cadre vide dans Trame) : rien n\'est imprimé à sa place.', p.slide.slideId, el.elementId); return null; }
        var img = noeud.querySelector('img');
        if (!img) { signaler('bloquant', 'image-non-rendue', nom(el) + ' : image non dessinée.', p.slide.slideId, el.elementId); return null; }
        return attendreImage(img).then(function (ok) {
          if (!ok) signaler('bloquant', 'image-manquante', nom(el) + ' : fichier image introuvable ou illisible ; le PDF serait incomplet.', p.slide.slideId, el.elementId);
        });
      }
      if (el.kind === 'table' && noeud.querySelector('.dm-workspace-table-host--overflow')) {
        signaler('info', 'tableau-deborde', nom(el) + ' : texte plus haut que le cadre (déjà signalé dans Trame) ; imprimé comme dans le Workspace.', p.slide.slideId, el.elementId);
      }
      if (el.kind === 'chart' && noeud.querySelector('.dm-workspace-chart__empty')) {
        signaler('info', 'graphique-vide', nom(el) + ' : aucune donnée à afficher (comme dans le Workspace).', p.slide.slideId, el.elementId);
      }
      return null;
    }));
  });

  window.__trameImpression = {
    pret: Promise.all(images).then(function () { return document.fonts ? document.fonts.ready : null; }).then(function () {
      var manquantes = policesDuProjet().filter(function (f) { return !policeDisponible(f); });
      manquantes.forEach(function (f) {
        signaler('avertissement', 'police-indisponible', 'Police « ' + f + ' » absente du serveur d\'export : remplacée (Calibri, Segoe UI, Arial) ; '
          + 'les retours à la ligne peuvent différer du Workspace.');
      });
      return new Promise(function (ok) { requestAnimationFrame(function () { requestAnimationFrame(ok); }); });   // rognages replacés
    }).then(function () {
      return { pages: pages.length, pagesDetail: pages.map(function (p) { return { slideId: p.slide.slideId, rang: p.rang, masquee: !!p.slide.hidden,
        largeurPt: p.taille.widthPt, hauteurPt: p.taille.heightPt }; }), avertissements: avertissements, pxParPt: PX_PAR_PT };
    })
  };
})();
