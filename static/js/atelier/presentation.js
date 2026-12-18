/* =============================================================================
   Trame : MODE PRÉSENTATION (V310, 15/12/2026)
   Vue « salle » : la slide en plein écran, dessinée par le moteur PUR du Workspace (workspace-render.js ›
   renderSlideContent, comme les miniatures et l'export PDF), bandeau discret (n/N, chrono, présentateur, quitter).
   Vue « présentateur » : seconde fenêtre (slide en cours, suivante, notes de l'orateur, chrono et durée cible),
   synchronisée par BroadcastChannel ; la salle reste la seule source de vérité, le présentateur lui envoie des commandes.
   Publie DeckMaker.presentation = { etat (logique pure, testée sous node), ouvrir(projet, options),
   presentateur(racine, options), dessinerSlide(hote, projet, slide) }.
   ========================================================================== */
(function (DM) {
  'use strict';

  /* --- Logique pure ------------------------------------------------------- */
  var MINUTE = 60000;

  /** Slides présentées : les slides masquées sont sautées, comme dans PowerPoint. */
  function ordre(projet) {
    return ((projet && projet.slides) || []).filter(function (s) { return s && !s.hidden; });
  }

  /** Rang de départ (0…n-1) : la slide demandée, ou la prochaine slide visible si elle est masquée. */
  function indexDepart(projet, slideId) {
    var toutes = (projet && projet.slides) || [], visibles = ordre(projet);
    if (!slideId || !visibles.length) return 0;
    var pos = -1;
    for (var i = 0; i < toutes.length; i++) if (toutes[i] && toutes[i].slideId === slideId) { pos = i; break; }
    if (pos < 0) return 0;
    for (var j = pos; j < toutes.length; j++) if (toutes[j] && !toutes[j].hidden) return visibles.indexOf(toutes[j]);
    return visibles.length - 1;
  }

  /**
   * Navigation : {index, n, fin} → nouvel état. « fin » = écran noir après la dernière slide.
   * Actions : suivante, precedente, premiere, derniere, {cmd:'aller', n} (rang 1…n).
   */
  function naviguer(etat, action) {
    var n = etat.n, index = etat.index, fin = !!etat.fin;
    if (!n) return { index: 0, n: 0, fin: true };
    var cmd = typeof action === 'string' ? action : action && action.cmd;
    if (cmd === 'suivante') {
      if (fin) return { index: index, n: n, fin: true };
      return index < n - 1 ? { index: index + 1, n: n, fin: false } : { index: n - 1, n: n, fin: true };
    }
    if (cmd === 'precedente') {
      if (fin) return { index: n - 1, n: n, fin: false };
      return { index: Math.max(0, index - 1), n: n, fin: false };
    }
    if (cmd === 'premiere') return { index: 0, n: n, fin: false };
    if (cmd === 'derniere') return { index: n - 1, n: n, fin: false };
    if (cmd === 'aller') {
      var k = Math.round(Number(action.n));
      if (!(k >= 1)) k = 1;
      return { index: Math.min(n, k) - 1, n: n, fin: false };
    }
    return { index: index, n: n, fin: fin };
  }

  /* Chrono : jamais lancé {debut:null, cumul:0, enPause:false} ; en marche {debut:t} ; en pause {debut:null, enPause:true}. */
  function chrono() { return { debut: null, cumul: 0, enPause: false }; }
  function ecoule(c, now) { return c.cumul + (c.debut !== null ? Math.max(0, now - c.debut) : 0); }
  function enMarche(c) { return c.debut !== null; }
  /** Démarrage automatique à la première navigation : sans effet s'il tourne déjà ou s'il a été mis en pause. */
  function demarrer(c, now) {
    return c.debut === null && !c.enPause ? { debut: now, cumul: c.cumul, enPause: false } : c;
  }
  function basculerPause(c, now) {
    return enMarche(c) ? { debut: null, cumul: ecoule(c, now), enPause: true } : { debut: now, cumul: c.cumul, enPause: false };
  }
  /** Remise à zéro : un chrono en marche repart de zéro, sinon il revient à « jamais lancé ». */
  function remettreAZero(c, now) {
    return enMarche(c) ? { debut: now, cumul: 0, enPause: false } : chrono();
  }

  /** Couleur du temps restant : null sans durée cible ; « proche » dans les 5 dernières minutes (20 % pour un exposé court). */
  function couleur(ecouleMs, cibleMs) {
    if (!(cibleMs > 0)) return null;
    var reste = cibleMs - ecouleMs;
    if (reste < 0) return 'depasse';
    return reste <= Math.min(5 * MINUTE, cibleMs * 0.2) ? 'proche' : 'normal';
  }

  function deux(n) { return (n < 10 ? '0' : '') + n; }
  /** 754 000 ms → « 12:34 » ; au-delà d'une heure « 1:02:03 ». */
  function formater(ms) {
    var s = Math.floor(Math.max(0, ms) / 1000), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? h + ':' + deux(m) + ':' + deux(s % 60) : deux(m) + ':' + deux(s % 60);
  }
  /** Libellé du temps restant : « Reste 12:34 » ou « Dépassé de 01:05 ». */
  function libelleRestant(ecouleMs, cibleMs) {
    if (!(cibleMs > 0)) return '';
    var reste = cibleMs - ecouleMs;
    return reste < 0 ? 'Dépassé de ' + formater(-reste) : 'Reste ' + formater(reste);
  }

  /**
   * Touche → commande, commune aux deux vues. saisie = chiffres déjà tapés (aller à la slide n).
   * Renvoie null pour une touche sans effet.
   */
  function toucheVersCommande(key, saisie) {
    saisie = saisie || '';
    if (/^[0-9]$/.test(key)) return { cmd: 'saisie', saisie: (saisie + key).slice(-4) };
    if (key === 'Enter') return saisie ? { cmd: 'aller', n: Number(saisie) } : { cmd: 'suivante' };
    if (key === 'Backspace') return saisie ? { cmd: 'saisie', saisie: saisie.slice(0, -1) } : { cmd: 'precedente' };
    if (key === 'Escape') return saisie ? { cmd: 'saisie', saisie: '' } : { cmd: 'quitter' };
    switch (key) {
      case 'ArrowRight': case 'ArrowDown': case 'PageDown': case ' ': case 'n': case 'N': return { cmd: 'suivante' };
      case 'ArrowLeft': case 'ArrowUp': case 'PageUp': return { cmd: 'precedente' };
      case 'Home': return { cmd: 'premiere' };
      case 'End': return { cmd: 'derniere' };
      case 'b': case 'B': case '.': return { cmd: 'noir' };
      case 'p': case 'P': return { cmd: 'pause' };
      case 'r': case 'R': return { cmd: 'zero' };
      case 's': case 'S': return { cmd: 'presentateur' };
      case 'f': case 'F': return { cmd: 'pleinEcran' };
      default: return null;
    }
  }

  var etat = Object.freeze({
    ordre: ordre, indexDepart: indexDepart, naviguer: naviguer,
    chrono: chrono, ecoule: ecoule, enMarche: enMarche, demarrer: demarrer, basculerPause: basculerPause,
    remettreAZero: remettreAZero, couleur: couleur, formater: formater, libelleRestant: libelleRestant,
    toucheVersCommande: toucheVersCommande
  });

  DM.presentation = { etat: etat };
  if (typeof document === 'undefined') return;   // tests sous node : logique pure seulement

  /* --- Dessin ------------------------------------------------------------- */
  function el(tag, cls, texte) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (texte !== undefined && texte !== null) n.textContent = texte;
    return n;
  }
  function bouton(cls, texte, titre) {
    var b = el('button', 'dm-pres-btn' + (cls ? ' ' + cls : ''), texte);
    b.type = 'button';
    if (titre) { b.title = titre; b.setAttribute('aria-label', titre); }
    return b;
  }

  /** Dessine la slide à l'échelle de l'hôte (bandes noires si les formats diffèrent). L'échelle = px par pt. */
  function dessinerSlide(hote, projet, slide) {
    hote.textContent = '';
    if (!slide) return null;
    var R = DM.workspace.render, U = DM.utils;
    var taille = U.slideSize(projet, slide);
    var W = hote.clientWidth, H = hote.clientHeight;
    if (!(W > 0) || !(H > 0)) return null;
    var echelle = Math.min(W / taille.widthPt, H / taille.heightPt);
    var cadre = el('div', 'dm-pres-cadre');
    cadre.style.width = (taille.widthPt * echelle) + 'px';
    cadre.style.height = (taille.heightPt * echelle) + 'px';
    cadre.style.setProperty('--dm-workspace-scale', String(echelle));
    // le format de slide du moteur est global : rendu au format de CETTE slide, puis celui du Workspace remis
    var avant = R.slideSize();
    R.setSlideSize(taille);
    try { cadre.appendChild(R.renderSlideContent(slide, { interactive: false })); }
    finally { R.setSlideSize(avant); }
    hote.appendChild(cadre);
    return cadre;
  }

  function lireCible() {
    try { var v = Number(localStorage.getItem('trame-presentation-cible')); return v > 0 ? v : 0; } catch (e) { return 0; }
  }
  function ecrireCible(minutes) {
    try { if (minutes > 0) localStorage.setItem('trame-presentation-cible', String(minutes)); else localStorage.removeItem('trame-presentation-cible'); }
    catch (e) { /* préférence facultative */ }
  }

  /* --- Vue salle ---------------------------------------------------------- */
  var ouverte = null;

  /**
   * Ouvre la présentation en plein écran au-dessus de la page.
   * options : slideId (départ), depuisDebut, urlPresentateur (page de la fenêtre présentateur), onFermer(slideId).
   * À appeler dans un geste de l'utilisateur (clic, touche) : le plein écran l'exige.
   */
  function ouvrir(projet, options) {
    if (ouverte) ouverte.fermer();
    options = options || {};
    var slides = ordre(projet);
    var nav = { index: options.depuisDebut ? 0 : indexDepart(projet, options.slideId), n: slides.length, fin: !slides.length };
    var ch = chrono(), noir = false, saisie = '', cibleMin = lireCible();
    var canalNom = 'trame-presentation-' + Math.random().toString(36).slice(2, 10);
    var canal = typeof BroadcastChannel === 'function' ? new BroadcastChannel(canalNom) : null;
    var popup = null, popupOuvertLe = 0, etaitPleinEcran = false, minuterie = null, masquage = null, ferme = false;
    var retourFocus = document.activeElement;

    var racine = el('div', 'dm-pres dm-pres--salle');
    racine.tabIndex = -1;
    racine.setAttribute('role', 'dialog');
    racine.setAttribute('aria-label', 'Présentation : ' + (projet.name || 'sans titre'));
    var scene = el('div', 'dm-pres-scene');
    var voile = el('div', 'dm-pres-voile');
    voile.hidden = true;
    var barre = el('div', 'dm-pres-barre');
    var bPrec = bouton('', '‹', 'Slide précédente (←)');
    var rang = el('span', 'dm-pres-rang');
    var bSuiv = bouton('', '›', 'Slide suivante (→, Espace)');
    var temps = el('span', 'dm-pres-temps');
    var reste = el('span', 'dm-pres-reste');
    var bPres = bouton('dm-pres-btn--texte', 'Présentateur', 'Ouvrir la fenêtre présentateur (S)');
    var bQuit = bouton('dm-pres-btn--texte', 'Quitter', 'Quitter la présentation (Échap)');
    if (!canal) bPres.hidden = true;
    [bPrec, rang, bSuiv, el('span', 'dm-pres-sep'), temps, reste, el('span', 'dm-pres-espace'), bPres, bQuit].forEach(function (n) { barre.appendChild(n); });
    var avis = el('div', 'dm-pres-avis');
    avis.hidden = true;
    avis.setAttribute('role', 'status');
    [scene, voile, barre, avis].forEach(function (n) { racine.appendChild(n); });
    document.body.appendChild(racine);

    function slideCourante() { return nav.fin ? null : slides[nav.index] || null; }
    function dessiner() {
      var s = slideCourante();
      if (s && !noir) dessinerSlide(scene, projet, s); else scene.textContent = '';
      voile.hidden = !(noir || nav.fin);
      voile.textContent = nav.fin && !noir ? (slides.length ? 'Fin de la présentation. Cliquez ou appuyez sur Échap pour quitter.' : 'Aucune slide à présenter : toutes sont masquées.') : '';
      rang.textContent = saisie ? 'Aller à ' + saisie + '…' : (slides.length ? (nav.fin ? 'Fin' : (nav.index + 1) + ' / ' + slides.length) : '0 / 0');
      bPrec.disabled = !slides.length || (!nav.fin && nav.index === 0);
      bSuiv.disabled = nav.fin;
      tic();
      diffuser();
    }
    function tic() {
      var now = Date.now(), e = ecoule(ch, now), c = couleur(e, cibleMin * MINUTE);
      temps.textContent = formater(e) + (ch.enPause ? ' (pause)' : '');
      reste.textContent = libelleRestant(e, cibleMin * MINUTE);
      reste.className = 'dm-pres-reste' + (c ? ' dm-pres-reste--' + c : '');
    }
    function etatDiffuse() {
      return { type: 'etat', index: nav.index, n: nav.n, fin: nav.fin, noir: noir, chrono: ch, cibleMin: cibleMin, saisie: saisie };
    }
    function diffuser() { if (canal) canal.postMessage(etatDiffuse()); }

    function montrerAvis(texte, duree) {
      avis.textContent = texte;
      avis.hidden = false;
      clearTimeout(montrerAvis.t);
      montrerAvis.t = setTimeout(function () { avis.hidden = true; }, duree || 6000);
    }
    function montrerBarre() {
      racine.classList.add('dm-pres--active');
      clearTimeout(masquage);
      masquage = setTimeout(function () { if (!barre.matches(':hover')) racine.classList.remove('dm-pres--active'); }, 2000);
    }

    function pleinEcran() {
      if (document.fullscreenElement === racine || !racine.requestFullscreen) return;
      try {
        var p = racine.requestFullscreen();
        if (p && p.catch) p.catch(function () { /* refusé : la présentation reste en pleine fenêtre */ });
      } catch (e) { /* idem */ }
    }
    function ouvrirPresentateur() {
      if (!canal || !options.urlPresentateur) return;
      if (popup && !popup.closed) { popup.focus(); return; }
      popupOuvertLe = Date.now();
      popup = window.open(options.urlPresentateur + '?canal=' + encodeURIComponent(canalNom), canalNom, 'popup,width=1280,height=800');
      if (!popup) montrerAvis('Fenêtre présentateur bloquée par le navigateur : autorisez les fenêtres pop-up pour Trame, puis appuyez sur S.', 9000);
    }

    function appliquer(c) {
      if (!c) return;
      var now = Date.now();
      switch (c.cmd) {
        case 'saisie': saisie = c.saisie; dessiner(); return;
        case 'noir': noir = !noir; saisie = ''; dessiner(); return;
        case 'pause': ch = basculerPause(ch, now); dessiner(); return;
        case 'zero': ch = remettreAZero(ch, now); dessiner(); return;
        case 'cible': cibleMin = Math.max(0, Math.round(Number(c.minutes) || 0)); ecrireCible(cibleMin); dessiner(); return;
        case 'presentateur': ouvrirPresentateur(); return;
        case 'pleinEcran': pleinEcran(); return;
        case 'quitter': fermer(); return;
        case 'suivante': case 'precedente': case 'premiere': case 'derniere': case 'aller':
          nav = naviguer(nav, c);
          noir = false; saisie = '';
          ch = demarrer(ch, now);
          dessiner();
          return;
        default: return;
      }
    }

    function onKey(e) {
      if (ferme) return;
      e.stopPropagation();   // le Workspace derrière ne reçoit rien (Suppr, Ctrl+Z…)
      if (e.key === 'F5') { e.preventDefault(); return; }   // jamais de rechargement : les modifications non enregistrées resteraient en plan
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      var c = toucheVersCommande(e.key, saisie);
      if (!c) return;
      e.preventDefault();
      appliquer(c);
    }
    function onClicScene(e) {
      if (e.button !== 0 || barre.contains(e.target)) return;
      if (nav.fin && !noir) { fermer(); return; }
      appliquer({ cmd: noir ? 'noir' : 'suivante' });
    }
    function onPleinEcran() {
      if (document.fullscreenElement === racine) { etaitPleinEcran = true; return; }
      if (!etaitPleinEcran || ferme) return;
      etaitPleinEcran = false;
      // Chrome quitte le plein écran quand une fenêtre pop-up s'ouvre : la présentation reste, en pleine fenêtre
      if (Date.now() - popupOuvertLe < 3000) {
        montrerAvis('Fenêtre présentateur ouverte. Revenez sur cette fenêtre et appuyez sur F pour repasser en plein écran.', 9000);
        return;
      }
      fermer();
    }
    function onMessage(ev) {
      var m = ev.data || {};
      if (m.type === 'bonjour') {
        canal.postMessage({ type: 'projet', projet: projet });
        diffuser();
      } else if (m.type === 'cmd') appliquer(m.cmd);
    }
    function onResize() { dessiner(); }

    function fermer() {
      if (ferme) return;
      ferme = true;
      var s = slideCourante() || slides[slides.length - 1];
      window.removeEventListener('keydown', onKey, true);
      window.removeEventListener('resize', onResize);
      document.removeEventListener('fullscreenchange', onPleinEcran);
      clearInterval(minuterie);
      clearTimeout(masquage);
      clearTimeout(montrerAvis.t);
      if (canal) { try { canal.postMessage({ type: 'fermee' }); } catch (e) { /* canal fermé */ } canal.close(); }
      if (popup && !popup.closed) popup.close();
      if (document.fullscreenElement === racine && document.exitFullscreen) document.exitFullscreen().catch(function () {});
      if (racine.parentNode) racine.parentNode.removeChild(racine);
      if (ouverte === api) ouverte = null;
      if (retourFocus && retourFocus.focus && retourFocus.isConnected) { try { retourFocus.focus(); } catch (e) { /* focus facultatif */ } }
      if (options.onFermer) options.onFermer(s ? s.slideId : null);
    }

    bPrec.addEventListener('click', function () { appliquer({ cmd: 'precedente' }); });
    bSuiv.addEventListener('click', function () { appliquer({ cmd: 'suivante' }); });
    bPres.addEventListener('click', ouvrirPresentateur);
    bQuit.addEventListener('click', fermer);
    racine.addEventListener('click', onClicScene);
    racine.addEventListener('mousemove', montrerBarre);
    racine.addEventListener('contextmenu', function (e) { e.preventDefault(); appliquer({ cmd: 'precedente' }); });
    window.addEventListener('keydown', onKey, true);
    window.addEventListener('resize', onResize);
    document.addEventListener('fullscreenchange', onPleinEcran);
    if (canal) canal.onmessage = onMessage;
    minuterie = setInterval(function () { tic(); }, 250);

    var api = { fermer: fermer, appliquer: appliquer, canal: canalNom, etat: function () { return etatDiffuse(); } };
    ouverte = api;
    pleinEcran();
    racine.focus();
    dessiner();
    montrerBarre();
    return api;
  }

  /* --- Vue présentateur --------------------------------------------------- */
  /**
   * Fenêtre présentateur : reçoit la présentation et son état de la salle (canal), lui envoie des commandes.
   * options : canal (nom du BroadcastChannel).
   */
  function presentateur(racine, options) {
    var canal = new BroadcastChannel(options.canal);
    var projet = null, slides = [], st = null, dessineIndex = null, saisie = '';
    var taille = 18;
    try { taille = Number(localStorage.getItem('trame-presentation-notes-taille')) || 18; } catch (e) { /* défaut */ }

    racine.className = 'dm-pres dm-pres--presentateur';
    racine.innerHTML = '';
    var haut = el('header', 'dm-prez-haut');
    var temps = el('span', 'dm-prez-temps', '00:00');
    var reste = el('span', 'dm-pres-reste');
    var heure = el('span', 'dm-prez-heure');
    var rang = el('span', 'dm-prez-rang');
    var bPause = bouton('dm-pres-btn--texte', 'Pause', 'Mettre le chrono en pause ou le reprendre (P)');
    var bZero = bouton('dm-pres-btn--texte', 'Remettre à zéro', 'Remettre le chrono à zéro (R)');
    var lCible = el('label', 'dm-prez-cible', 'Durée cible ');
    var iCible = el('input');
    iCible.type = 'number'; iCible.min = '0'; iCible.max = '600'; iCible.step = '1'; iCible.placeholder = 'aucune';
    lCible.appendChild(iCible);
    lCible.appendChild(document.createTextNode(' min'));
    [temps, reste, el('span', 'dm-pres-espace'), lCible, bPause, bZero, heure].forEach(function (n) { haut.appendChild(n); });

    var corps = el('div', 'dm-prez-corps');
    var colSlides = el('section', 'dm-prez-slides');
    var hoteCourante = el('div', 'dm-prez-courante');
    var nav = el('div', 'dm-prez-nav');
    var bPrec = bouton('', '‹', 'Slide précédente (←)');
    var bSuiv = bouton('', '›', 'Slide suivante (→, Espace)');
    var bNoir = bouton('dm-pres-btn--texte', 'Écran noir', 'Écran noir dans la salle (B)');
    [bPrec, rang, bSuiv, el('span', 'dm-pres-espace'), bNoir].forEach(function (n) { nav.appendChild(n); });
    var titreSuivante = el('div', 'dm-prez-etiquette', 'Suivante');
    var hoteSuivante = el('div', 'dm-prez-suivante');
    [hoteCourante, nav, titreSuivante, hoteSuivante].forEach(function (n) { colSlides.appendChild(n); });
    var colNotes = el('section', 'dm-prez-notes');
    var notesTete = el('div', 'dm-prez-notes-tete');
    notesTete.appendChild(el('span', 'dm-prez-etiquette', 'Notes de l’orateur'));
    notesTete.appendChild(el('span', 'dm-pres-espace'));
    var bMoins = bouton('dm-pres-btn--texte', 'A−', 'Réduire le texte des notes');
    var bPlus = bouton('dm-pres-btn--texte', 'A+', 'Agrandir le texte des notes');
    notesTete.appendChild(bMoins);
    notesTete.appendChild(bPlus);
    var notes = el('div', 'dm-prez-notes-texte');
    colNotes.appendChild(notesTete);
    colNotes.appendChild(notes);
    corps.appendChild(colSlides);
    corps.appendChild(colNotes);
    var attente = el('div', 'dm-prez-attente', 'Connexion à la présentation…');
    racine.appendChild(haut);
    racine.appendChild(corps);
    racine.appendChild(attente);

    function envoyer(c) { canal.postMessage({ type: 'cmd', cmd: c }); }
    function appliquerTaille() {
      notes.style.fontSize = taille + 'px';
      try { localStorage.setItem('trame-presentation-notes-taille', String(taille)); } catch (e) { /* facultatif */ }
    }
    function tic() {
      var d = new Date();
      heure.textContent = deux(d.getHours()) + ':' + deux(d.getMinutes());
      if (!st) return;
      var e = ecoule(st.chrono, Date.now()), c = couleur(e, st.cibleMin * MINUTE);
      temps.textContent = formater(e);
      temps.classList.toggle('dm-prez-temps--pause', !!st.chrono.enPause);
      reste.textContent = libelleRestant(e, st.cibleMin * MINUTE);
      reste.className = 'dm-pres-reste' + (c ? ' dm-pres-reste--' + c : '');
    }
    function dessiner(force) {
      if (!projet || !st) return;
      attente.hidden = true;
      var cle = st.fin ? 'fin' : st.index;
      if (force || cle !== dessineIndex) {
        dessineIndex = cle;
        var cour = st.fin ? null : slides[st.index], suiv = st.fin ? null : slides[st.index + 1];
        if (cour) dessinerSlide(hoteCourante, projet, cour);
        else { hoteCourante.textContent = ''; hoteCourante.appendChild(el('div', 'dm-prez-vide', 'Fin de la présentation')); }
        if (suiv) dessinerSlide(hoteSuivante, projet, suiv);
        else { hoteSuivante.textContent = ''; hoteSuivante.appendChild(el('div', 'dm-prez-vide', st.fin ? '' : 'Fin de la présentation')); }
        var texte = cour && cour.notes ? String(cour.notes) : '';
        notes.textContent = texte || 'Aucune note pour cette slide.';
        notes.classList.toggle('dm-prez-notes-texte--vide', !texte);
        notes.scrollTop = 0;
      }
      rang.textContent = st.saisie ? 'Aller à ' + st.saisie + '…' : (st.fin ? 'Fin' : (st.index + 1) + ' / ' + st.n);
      hoteCourante.classList.toggle('dm-prez-courante--noir', !!st.noir);
      bNoir.setAttribute('aria-pressed', String(!!st.noir));
      bPause.textContent = st.chrono.enPause ? 'Reprendre' : 'Pause';
      bPrec.disabled = !st.n || (!st.fin && st.index === 0);
      bSuiv.disabled = !!st.fin;
      if (document.activeElement !== iCible) iCible.value = st.cibleMin ? String(st.cibleMin) : '';
      saisie = st.saisie || '';
      tic();
    }

    canal.onmessage = function (ev) {
      var m = ev.data || {};
      if (m.type === 'projet') {
        projet = m.projet; slides = ordre(projet);
        document.title = 'Présentateur · ' + (projet.name || 'Présentation');
        dessiner(true);
      } else if (m.type === 'etat') {
        st = m; dessiner(false);
      } else if (m.type === 'fermee') {
        attente.hidden = false;
        attente.textContent = 'La présentation est terminée. Vous pouvez fermer cette fenêtre.';
        try { window.close(); } catch (e) { /* fenêtre ouverte à la main */ }
      }
    };
    window.addEventListener('keydown', function (e) {
      if (e.target === iCible) return;
      if (e.key === 'F5') { e.preventDefault(); return; }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      var c = toucheVersCommande(e.key, saisie);
      if (!c || c.cmd === 'presentateur' || c.cmd === 'pleinEcran') return;
      e.preventDefault();
      envoyer(c);
    });
    bPrec.addEventListener('click', function () { envoyer({ cmd: 'precedente' }); });
    bSuiv.addEventListener('click', function () { envoyer({ cmd: 'suivante' }); });
    bNoir.addEventListener('click', function () { envoyer({ cmd: 'noir' }); });
    bPause.addEventListener('click', function () { envoyer({ cmd: 'pause' }); });
    bZero.addEventListener('click', function () { envoyer({ cmd: 'zero' }); });
    iCible.addEventListener('change', function () { envoyer({ cmd: 'cible', minutes: Number(iCible.value) || 0 }); });
    bMoins.addEventListener('click', function () { taille = Math.max(12, taille - 2); appliquerTaille(); });
    bPlus.addEventListener('click', function () { taille = Math.min(48, taille + 2); appliquerTaille(); });
    window.addEventListener('resize', function () { dessiner(true); });
    appliquerTaille();
    setInterval(tic, 250);
    canal.postMessage({ type: 'bonjour' });
    setTimeout(function () {
      if (!projet) attente.textContent = 'Aucune présentation en cours. Lancez « Présenter » dans Trame, puis appuyez sur S.';
    }, 3000);
    tic();
    return { canal: canal };
  }

  DM.presentation.ouvrir = ouvrir;
  DM.presentation.presentateur = presentateur;
  DM.presentation.dessinerSlide = dessinerSlide;
})(window.DeckMaker = window.DeckMaker || {});
