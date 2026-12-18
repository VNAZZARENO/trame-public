/* =============================================================================
   Trame : OBJETS QUERY (09/12/2026, lot 1 ; 10/12/2026, lot 2) : tableaux importés d'une requête Query et graphiques
   importés d'un graphique Visualize de Query (lien queryLink, kind table ou chart)
   -----------------------------------------------------------------------------
   Un objet Query est un VRAI tableau ou graphique Trame : rendu, enregistré et exporté comme les autres. Cette page ne fait que :
   - insérer (onglet « Insérer ») un tableau depuis la banque de requêtes de Query (dossiers, paramètres Fonds et Date,
     colonnes, clé, colonnes libres), ou un graphique depuis un graphique Visualize de Query (dossiers, Fonds et Date,
     aperçu converti en graphique Trame, ou raison du refus), après un aperçu exécuté par le serveur Trame ;
   - lister les objets reliés de la présentation : actualiser, reprendre la nouvelle version de Query, ouvrir la requête
     dans Query, délier (les valeurs restent), saisies orphelines.
   Toute modification passe par commit() (une étape Annuler / Rétablir, contrat validé). Les calculs (exécution,
   conversion, accroche des saisies libres par clé) sont faits par le serveur (trame/query_source.py) ; rien n'est lu
   à l'ouverture d'une présentation ni à l'export.

   Verrou (lockViolation) : valeurs des colonnes reliées, lignes et colonnes d'un tableau relié viennent de Query ; la mise
   en forme, le tri, les en-têtes et les colonnes libres restent modifiables. Graphique relié : séries, catégories, parts
   et valeurs viennent de Query ; couleurs, type (colonnes, barres, courbes, aires), titres, légende et noms affichés des
   séries restent modifiables.
   Publie : DeckMaker.queryAutomation = { open(ctx), lockViolation(before, after), collect(project), contexte(project, slide),
   refreshAll(ctx) : tous les objets reliés, sans fenêtre (menu Recalcul, « Actualiser les données + recalculer ») }
   ========================================================================== */
(function (DM) {
  'use strict';

  var U = DM.utils;
  var versions = Object.create(null);   // id de requête → révision actuelle dans Query (null = disparue) ; mémoire de la page
  var versionsG = Object.create(null);  // id de graphique Visualize → révision actuelle dans Query (lot 2)
  var TYPES_VIZ = { bar: 'Barres', line: 'Courbes', pie: 'Camembert', scatter: 'Nuage de points', histogram: 'Histogramme' };
  var TYPES_TRAME = { column: 'colonnes', bar: 'barres', line: 'courbes', area: 'aires', pie: 'camembert', doughnut: 'anneau', scatter: 'nuage de points' };

  function esc(s) { return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function frDay(iso) { return typeof iso === 'string' && /^\d{4}-\d{2}-\d{2}/.test(iso) ? iso.slice(8, 10) + '/' + iso.slice(5, 7) + '/' + iso.slice(0, 4) : 'date inconnue'; }
  function frStamp(iso) {
    var d = iso ? new Date(iso) : null;
    if (!d || isNaN(d.getTime())) return 'date inconnue';
    var p = function (n) { return (n < 10 ? '0' : '') + n; };
    return p(d.getDate()) + '/' + p(d.getMonth() + 1) + '/' + d.getFullYear() + ' à ' + p(d.getHours()) + ':' + p(d.getMinutes());
  }
  var CADENAS = '<span class="dm-qr-verrou" role="img" aria-label="Données MANDATES : mot de passe demandé" title="Données MANDATES : mot de passe demandé"><svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true"><path d="M4 7.5h8v6H4zM5.5 7.5V5.5a2.5 2.5 0 0 1 5 0v2"/></svg></span>';
  function verrou(p) { return p && p.length ? CADENAS : ''; }      // « mandates » ou liste de protections
  function plural(n, one, many) { return n + ' ' + (n > 1 ? (many || one + 's') : one); }
  function message(e) { return e && e.message ? e.message : String(e || 'Erreur'); }

  /* --- lecture du modèle -------------------------------------------------------------------------------------- */
  function collect(project) {
    var out = [];
    (project.slides || []).forEach(function (s, i) {
      (s.elements || []).forEach(function (e) { if (e && e.queryLink && typeof e.queryLink === 'object') out.push({ slide: s, index: i, element: e, link: e.queryLink }); });
    });
    return out;
  }
  function fondsDeSlide(slide) {
    var p = slide && slide.templateRef && slide.templateRef.params;
    return p && typeof p.fonds === 'string' && /^[A-Z0-9_]{2,12}$/.test(p.fonds) ? p.fonds : null;
  }
  function contexte(project, slide) { return { pitAnchor: project.pitAnchor || null, fondsSlide: fondsDeSlide(slide) }; }

  /* --- verrou : données contrôlées par Query -------------------------------------------------------------------- */
  function byFirst(a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0; }
  function lockSigChart(e) {   // séries, catégories, parts et valeurs viennent de Query ; le libellé affiché d'une série est libre
    var c = e.content || {};
    return JSON.stringify([c.xKind, (c.series || []).map(function (s) { return [s.seriesKey, s.cachedPoints]; }).sort(byFirst),
      (c.slices || []).map(function (p) { return [p.sliceKey, p.label, p.value]; }).sort(byFirst)]);
  }
  function lockSig(e) {
    if (e.kind === 'chart') return lockSigChart(e);
    var c = e.content || {}, l = e.queryLink || {}, m = l.mapping || {}, head = m.headerRow;
    var mapped = Object.create(null);
    (m.columns || []).forEach(function (p) { mapped[p[1]] = true; });
    return JSON.stringify([(c.columns || []).map(function (x) { return x.columnKey; }),
      (c.rows || []).filter(function (r) { return r.rowKey !== head; }).map(function (r) {
        return [r.rowKey, Object.keys(r.cells || {}).filter(function (k) { return mapped[k]; }).sort().map(function (k) { return [k, (r.cells[k] || {}).value]; })];
      }).sort(function (a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0; })]);
  }
  function lockViolation(before, after) {
    var msg = null, linked = Object.create(null);
    (before.slides || []).forEach(function (s) { (s.elements || []).forEach(function (e) { if (e.queryLink) linked[e.elementId] = e; }); });
    (after.slides || []).forEach(function (s) {
      (s.elements || []).forEach(function (e) {
        var p = linked[e.elementId];
        if (msg || !p) return;                       // objet nouveau (copie, collage) ou non relié : rien à garder
        if (JSON.stringify(p.queryLink) !== JSON.stringify(e.queryLink || null)) {
          msg = 'La liaison Query de « ' + p.queryLink.source.name + ' » se modifie uniquement depuis la fenêtre Query (bouton Query).';
        } else if (lockSig(p) !== lockSig(e) && p.kind === 'chart') {
          msg = 'Graphique relié à Query (« ' + p.queryLink.source.name + ' ») : ses séries, ses catégories et ses valeurs viennent du graphique Visualize. ' +
            'La mise en forme (couleurs, type colonnes ou courbes, titres, légende, noms affichés des séries) reste modifiable ; pour changer le calcul, modifiez le graphique dans Query puis reprenez la nouvelle version.';
        } else if (lockSig(p) !== lockSig(e)) {
          msg = 'Tableau relié à Query (« ' + p.queryLink.source.name + ' ») : ses lignes, ses colonnes et les valeurs des colonnes reliées viennent de la requête. ' +
            'La mise en forme, le tri, les en-têtes et les colonnes libres restent modifiables ; pour changer le calcul, modifiez la requête dans Query puis reprenez la nouvelle version.';
        }
      });
    });
    return msg;
  }

  /* Fonds des lignes par rang, première ligne sous l'en-tête = impaire. Même règle que trame/query_source.py › poser_bandes. */
  function poserBandes(e) {
    var b = e.queryLink && e.queryLink.bandes;
    if (!b) return;
    e.style = e.style || {};
    var st = e.style.rowStyles = e.style.rowStyles || {}, head = e.queryLink.mapping.headerRow;
    e.content.rows.filter(function (r) { return r.rowKey !== head; }).forEach(function (r, i) {
      var c = i % 2 === 0 ? b.impaire : b.paire, s = st[r.rowKey] = st[r.rowKey] || {};
      if (c) s.background = c; else delete s.background;
      if (!Object.keys(s).length) delete st[r.rowKey];
    });
  }

  /* --- actualisation de toute la présentation (menu Recalcul, 10/12/2026) ------------------------------------------
     Lectures en parallèle puis UNE seule transaction (une seule annulation). Un refus garde les valeurs de cet objet et
     n'empêche pas les autres. Données MANDATES : relues seulement si leur session est déjà ouverte, jamais de mot de passe
     demandé au détour d'un recalcul. Rend { total, ok, refus: [texte], mandates } (mandates = objets laissés de côté). */
  async function refreshAll(ctx) {
    var tous = collect(ctx.project()), cibles = tous.filter(function (x) { return !x.link.protection || ctx.gsmOuvert(); });
    var bilan = { total: tous.length, ok: 0, refus: [], mandates: tous.length - cibles.length };
    if (!cibles.length) return bilan;
    var lus = await Promise.all(cibles.map(async function (x) {
      var nom = x.element.name || x.link.source.name, avant = JSON.stringify(x.element);
      try {
        var r = await ctx.adapter.actualiser({ element: x.element, contexte: contexte(ctx.project(), x.slide), reprendre: false, forcer: true });
        return { id: x.element.elementId, nom: nom, avant: avant, nouveau: r.element };
      } catch (e) { return { nom: nom, erreur: message(e) }; }
    }));
    lus.forEach(function (l) { if (l.erreur) bilan.refus.push(l.nom + ' : ' + l.erreur); });
    var bons = lus.filter(function (l) { return l.nouveau; });
    if (!bons.length) return bilan;
    var changes = [], res = ctx.commit('query:actualiser-tout', function (draft) {
      bons.forEach(function (l) {
        var loc = U.findElement(draft, l.id);
        if (!loc || JSON.stringify(loc.element) !== l.avant) { changes.push(l.nom + ' : modifié pendant la lecture, relancez'); return; }
        loc.element.content = l.nouveau.content; loc.element.queryLink = l.nouveau.queryLink; loc.element.style = l.nouveau.style;
      });
    });
    if (res && res.ok === false) bilan.refus.push(res.message || 'Actualisation refusée.');
    else { bilan.refus = bilan.refus.concat(changes); bilan.ok = bons.length - changes.length; }
    return bilan;
  }

  /* --- page ---------------------------------------------------------------------------------------------------- */
  function open(ctx) {
    var host = ctx.root, destroyed = false, view = ctx.mode === 'list' ? 'list' : 'insert', busy = false, aDelier = null;
    var state = { banque: null, erreurBanque: null, filtre: '', ouverts: {}, choisie: null, params: null, apercu: null, erreur: null, cols: [], cle: [], libres: [], chargement: false };
    // lot 2 : graphique depuis Visualize (même parcours : banque par dossier, Fonds et Date, aperçu, insertion)
    var sg = { banque: null, erreurBanque: null, filtre: '', ouverts: {}, choisie: null, params: null, apercu: null, erreur: null, chargement: false };
    var genre = ctx.genre === 'chart' ? 'chart' : 'table';
    var page = document.createElement('div');
    page.className = 'dm-workspace-overlay dm-qr-page';
    page.setAttribute('data-dm-ui-only', '');
    var box = document.createElement('div');
    box.className = 'dm-workspace-dialog dm-qr-main';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-label', 'Objets Query');
    page.appendChild(box);
    var previousFocus = document.activeElement;
    host.appendChild(page);

    function project() { return ctx.project(); }
    function slideCourante() { var f = U.findSlide(project(), ctx.slideId()); return f ? f.slide : null; }
    function slideNumero(id) { var n = 0; (project().slides || []).some(function (s, i) { if (s.slideId === id) { n = i + 1; return true; } return false; }); return n; }
    function lienQuery(id, kind) {
      if (!ctx.page) return null;
      if (kind === 'chart') return ctx.page.replace(/\/+$/, '') + '/visualize?viz=' + encodeURIComponent(id);
      return ctx.page + (ctx.page.indexOf('?') === -1 ? '?' : '&') + 'saved=' + encodeURIComponent(id);
    }

    function close() {
      if (destroyed) return;
      destroyed = true;
      document.removeEventListener('keydown', onKey, true);
      if (page.parentNode) page.parentNode.removeChild(page);
      if (previousFocus && previousFocus.focus) try { previousFocus.focus(); } catch (e) { /* ignoré */ }
      if (ctx.onClose) ctx.onClose();
    }
    function onKey(ev) {
      if (document.querySelector('dialog.mandates-session[open]')) return;   // Échap ferme d'abord la fenêtre de mot de passe
      if (ev.key === 'Escape' && !busy) { ev.stopPropagation(); ev.preventDefault(); close(); }
    }
    document.addEventListener('keydown', onKey, true);

    /* --- banque -------------------------------------------------------------------------------------------- */
    function chargerBanque() {
      state.erreurBanque = null;
      ctx.adapter.banque().then(function (b) { state.banque = b; render(); }, function (e) { state.erreurBanque = message(e); render(); });
    }
    function chargerBanqueG() {
      sg.erreurBanque = null;
      if (!ctx.adapter.graphiques) { sg.erreurBanque = 'Graphiques de Query indisponibles sur ce serveur.'; render(); return; }
      ctx.adapter.graphiques().then(function (b) { sg.banque = b; render(); }, function (e) { sg.erreurBanque = message(e); render(); });
    }
    function charger() { if (genre === 'chart') { if (!sg.banque) chargerBanqueG(); } else if (!state.banque) chargerBanque(); }
    function arbreG() {
      var q = sg.filtre.trim().toLowerCase(), groupes = {};
      (sg.banque.graphiques || []).forEach(function (r) {
        if (q && (r.name + ' ' + (r.description || '') + ' ' + (r.groupe || '')).toLowerCase().indexOf(q) === -1) return;
        var g = r.groupe || 'Autres';
        (groupes[g] = groupes[g] || []).push(r);
      });
      var noms = Object.keys(groupes).sort(function (a, b) { return a === 'Autres' ? 1 : b === 'Autres' ? -1 : a.localeCompare(b, 'fr'); });
      if (!noms.length) return '<p class="dm-qr-vide">' + (q ? 'Aucun graphique ne correspond.' : 'Aucun graphique sauvegardé dans Visualize.') + '</p>';
      return noms.map(function (g) {
        var ouvert = q || sg.ouverts[g] || (sg.choisie && (sg.choisie.groupe || 'Autres') === g);
        return '<div class="dm-qr-groupe"><button type="button" class="dm-qr-groupe__tete" data-act="groupe-g" data-g="' + esc(g) + '" aria-expanded="' + !!ouvert + '">' +
          '<span class="dm-qr-chevron' + (ouvert ? ' is-open' : '') + '" aria-hidden="true"></span><span>' + esc(g) + '</span><span class="dm-qr-compte">' + groupes[g].length + '</span></button>' +
          (ouvert ? '<ul>' + groupes[g].sort(function (a, b) { return a.name.localeCompare(b.name, 'fr'); }).map(function (r) {
            var on = sg.choisie && sg.choisie.id === r.id;
            return '<li><button type="button" class="dm-qr-req' + (on ? ' is-on' : '') + '" data-act="choisir-g" data-id="' + esc(r.id) + '" title="' + esc(r.description || r.name) + '">' +
              esc(r.name) + verrou(r.protection) + '<span class="dm-qr-type">' + esc(TYPES_VIZ[r.type] || 'à terminer') + '</span></button></li>';
          }).join('') + '</ul>' : '') + '</div>';
      }).join('');
    }
    function arbre() {
      var b = state.banque, q = state.filtre.trim().toLowerCase(), groupes = {};
      (b.requetes || []).forEach(function (r) {
        if (q && (r.name + ' ' + (r.description || '') + ' ' + (r.groupe || '')).toLowerCase().indexOf(q) === -1) return;
        var g = r.groupe || 'Autres';
        (groupes[g] = groupes[g] || []).push(r);
      });
      var noms = Object.keys(groupes).sort(function (a, b) { return a === 'Autres' ? 1 : b === 'Autres' ? -1 : a.localeCompare(b, 'fr'); });
      if (!noms.length) return '<p class="dm-qr-vide">' + (q ? 'Aucune requête ne correspond.' : 'Aucune requête sauvegardée dans Query.') + '</p>';
      return noms.map(function (g) {
        var ouvert = q || state.ouverts[g] || (state.choisie && (state.choisie.groupe || 'Autres') === g);
        return '<div class="dm-qr-groupe"><button type="button" class="dm-qr-groupe__tete" data-act="groupe" data-g="' + esc(g) + '" aria-expanded="' + !!ouvert + '">' +
          '<span class="dm-qr-chevron' + (ouvert ? ' is-open' : '') + '" aria-hidden="true"></span><span>' + esc(g) + '</span><span class="dm-qr-compte">' + groupes[g].length + '</span></button>' +
          (ouvert ? '<ul>' + groupes[g].sort(function (a, b) { return a.name.localeCompare(b.name, 'fr'); }).map(function (r) {
            var on = state.choisie && state.choisie.id === r.id;
            return '<li><button type="button" class="dm-qr-req' + (on ? ' is-on' : '') + '" data-act="choisir" data-id="' + esc(r.id) + '" title="' + esc(r.description || r.name) + '">' + esc(r.name) + verrou(r.protection) + '</button></li>';
          }).join('') + '</ul>' : '') + '</div>';
      }).join('');
    }

    /* --- paramètres ----------------------------------------------------------------------------------------- */
    function paramsDefaut() {
      return { asOf: 'presentation', fonds: fondsDeSlide(slideCourante()) ? 'presentation' : 'requete', fondsTexte: '', dateTexte: '' };
    }
    function paramsEnvoyes(params) {
      var p = params || state.params, fonds = p.fonds, asOf = p.asOf;
      if (fonds === 'liste') {
        fonds = p.fondsTexte.toUpperCase().split(/[\s,;]+/).filter(Boolean);
        if (!fonds.length) throw new Error('Indiquez au moins un code de fonds (ex. FUND_A, FUND_B).');
      }
      if (asOf === 'date') {
        if (!/^\d{4}-\d{2}-\d{2}$/.test(p.dateTexte)) throw new Error('Choisissez la date précise.');
        asOf = p.dateTexte;
      }
      return { asOf: asOf, fonds: fonds };
    }
    function ancreTexte() {
      var TD = DM.tableData, v = TD && typeof TD.parisNow === 'function' ? TD.parisNow() : null;
      return v ? frDay(v) : 'aujourd’hui';
    }
    function blocParams(st, chart) {
      var p = st.params, fs = fondsDeSlide(slideCourante()), r = st.choisie, a = chart ? 'data-pg' : 'data-p';
      var q = r.query || {}, fondsReq = chart ? 'celui des requêtes' : q.fonds === undefined || q.fonds === null ? 'aucun' : Array.isArray(q.fonds) ? q.fonds.join(', ') : q.fonds;
      var quoi = chart ? 'Réglage du graphique' : 'Réglage de la requête';
      var opt = function (v, l, on) { return '<option value="' + v + '"' + (on ? ' selected' : '') + '>' + esc(l) + '</option>'; };
      return '<div class="dm-qr-params">' +
        '<label class="dm-qr-champ"><span>Fonds</span><select ' + a + '="fonds">' +
        (fs ? opt('presentation', 'Fonds de la slide (' + fs + ')', p.fonds === 'presentation') : '') +
        opt('requete', quoi + ' (' + fondsReq + ')', p.fonds === 'requete') + opt('tous', 'Tous les fonds', p.fonds === 'tous') +
        opt('liste', 'Choisir…', p.fonds === 'liste') + '</select>' +
        (p.fonds === 'liste' ? '<input type="text" ' + a + '="fondsTexte" placeholder="FUND_A, FUND_B" value="' + esc(p.fondsTexte) + '" aria-label="Codes des fonds">' : '') + '</label>' +
        '<label class="dm-qr-champ"><span>Date</span><select ' + a + '="asOf">' +
        opt('presentation', 'Date de la présentation (' + ancreTexte() + ')', p.asOf === 'presentation') +
        opt('requete', quoi + ' (' + (chart ? 'dates des requêtes' : q.as_of || 'dernière disponible') + ')', p.asOf === 'requete') +
        opt('date', 'Date précise…', p.asOf === 'date') + '</select>' +
        (p.asOf === 'date' ? '<input type="date" ' + a + '="dateTexte" value="' + esc(p.dateTexte) + '" aria-label="Date précise">' : '') + '</label>' +
        '<button type="button" class="dm-xl-btn" data-act="' + (chart ? 'apercu-g' : 'apercu') + '"' + (st.chargement ? ' disabled' : '') + '>' + (st.apercu ? 'Relancer l’aperçu' : 'Aperçu') + '</button></div>';
    }

    /* --- aperçu et choix des colonnes ----------------------------------------------------------------------- */
    var FORMATS = { percent: '%', currency: '€', number: 'nombre', date: 'date', text: 'texte' };
    function preparerColonnes(a) {
      var anciennes = {};
      state.cols.forEach(function (c) { anciennes[c.col] = c; });
      state.cols = a.columns.map(function (c, i) {
        var o = anciennes[c.name];
        var constante = a.rows.length > 1 && a.rows.every(function (r) { return r[i] === a.rows[0][i]; });   // ex. fonds et date d'un seul fonds
        return { col: c.name, dtype: c.dtype, format: c.format, garder: o ? o.garder : c.name !== 'isin' && !constante, header: o ? o.header : c.name };
      });
      var n = 0;
      state.cols.forEach(function (c) { if (c.garder && !anciennes[c.col] && ++n > 8) c.garder = false; });
      var noms = a.columns.map(function (c) { return c.name; });
      state.cle = state.cle.filter(function (k) { return noms.indexOf(k) !== -1; });
      if (!state.cle.length) state.cle = noms.indexOf('isin') !== -1 ? (noms.indexOf('fonds') !== -1 && /tous|,/.test(JSON.stringify(state.params.fonds)) ? ['fonds', 'isin'] : ['isin']) : [noms[0]];
    }
    function blocApercu() {
      if (state.chargement) return '<div class="dm-qr-attente" role="status"><span class="dm-qr-spin" aria-hidden="true"></span>Exécution dans Query…</div>';
      if (state.erreur) return '<div class="dm-qr-erreur" role="alert">' + esc(state.erreur) + '</div>';
      var a = state.apercu;
      if (!a) return '<p class="dm-qr-aide">L’aperçu exécute la requête avec ces réglages ; rien n’est encore inséré.</p>';
      var served = Object.keys(a.served || {}).map(function (k) { return (k ? k + ' ' : '') + frDay(a.served[k]); });
      var tropLong = a.n_rows > a.lignesMax;
      var meta = '<p class="dm-qr-meta">' + plural(a.n_rows, 'ligne') + (served.length ? ' · servie au ' + esc(served.slice(0, 4).join(', ')) + (served.length > 4 ? '…' : '') : '') +
        (a.requested ? ' · demandée au ' + frDay(a.requested) : '') + (a.fromCache ? ' · déjà lue' : '') + '</p>';
      var warn = (a.warnings || []).map(function (w) { return '<li>' + esc(w) + '</li>'; }).join('');
      var lignes = '<table class="dm-qr-cols"><thead><tr><th scope="col">Afficher</th><th scope="col">Colonne Query</th><th scope="col">En-tête dans Trame</th><th scope="col">Format</th><th scope="col">Clé</th></tr></thead><tbody>' +
        state.cols.map(function (c, i) {
          return '<tr><td><input type="checkbox" data-col="' + i + '" data-f="garder"' + (c.garder ? ' checked' : '') + ' aria-label="Afficher ' + esc(c.col) + '"></td>' +
            '<td><code>' + esc(c.col) + '</code></td>' +
            '<td><input type="text" data-col="' + i + '" data-f="header" value="' + esc(c.header) + '"' + (c.garder ? '' : ' disabled') + ' aria-label="En-tête de ' + esc(c.col) + '"></td>' +
            '<td>' + esc(FORMATS[c.format.kind] || c.format.kind) + '</td>' +
            '<td><input type="checkbox" data-col="' + i + '" data-f="cle"' + (state.cle.indexOf(c.col) !== -1 ? ' checked' : '') + ' aria-label="' + esc(c.col) + ' dans la clé"></td></tr>';
        }).join('') + '</tbody></table>';
      var gardees = state.cols.filter(function (c) { return c.garder; });
      var idx = gardees.map(function (c) { return a.columns.map(function (x) { return x.name; }).indexOf(c.col); });
      var echantillon = '<div class="dm-qr-echantillon"><table><thead><tr>' + gardees.map(function (c) { return '<th scope="col">' + esc(c.header) + '</th>'; }).join('') +
        state.libres.map(function (h) { return '<th scope="col" class="is-libre">' + esc(h) + '</th>'; }).join('') + '</tr></thead><tbody>' +
        a.rows.slice(0, 8).map(function (r) { return '<tr>' + idx.map(function (j, n) { return '<td class="' + (gardees[n].format.kind === 'text' || gardees[n].format.kind === 'date' ? '' : 'is-num') + '">' + esc(r[j]) + '</td>'; }).join('') + state.libres.map(function () { return '<td class="is-libre"></td>'; }).join('') + '</tr>'; }).join('') +
        '</tbody></table>' + (a.rows.length > 8 ? '<p class="dm-qr-aide">' + plural(a.rows.length - 8, 'autre ligne') + '.</p>' : '') + '</div>';
      var libres = '<div class="dm-qr-libres"><h4>Colonnes libres</h4><p class="dm-qr-aide">Saisies à la main dans Trame, à droite ; chaque saisie suit sa ligne par la clé quand le résultat change.</p>' +
        state.libres.map(function (h, i) { return '<div class="dm-qr-libre"><input type="text" data-libre="' + i + '" value="' + esc(h) + '" aria-label="En-tête de la colonne libre ' + (i + 1) + '"><button type="button" class="dm-xl-btn dm-xl-btn--ghost" data-act="retirer-libre" data-i="' + i + '">Retirer</button></div>'; }).join('') +
        '<button type="button" class="dm-xl-btn dm-xl-btn--ghost" data-act="ajouter-libre">Ajouter une colonne libre</button></div>';
      return meta + (warn ? '<ul class="dm-qr-avert">' + warn + '</ul>' : '') +
        (tropLong ? '<div class="dm-qr-erreur" role="alert">' + plural(a.n_rows, 'ligne') + ', ' + a.lignesMax + ' au plus sur une slide : filtrez ou limitez la requête dans Query.</div>' : '') +
        lignes + echantillon + libres;
    }
    function choixGenre() {
      var b = function (g, l) { return '<button type="button" role="radio" aria-checked="' + (genre === g) + '" class="dm-qr-genre__btn' + (genre === g ? ' is-on' : '') + '" data-act="genre" data-g="' + g + '">' + l + '</button>'; };
      return '<div class="dm-qr-genre" role="radiogroup" aria-label="Objet à insérer">' + b('table', 'Tableau depuis une requête') + b('chart', 'Graphique depuis Visualize') + '</div>';
    }
    function viewInsert() { return choixGenre() + (genre === 'chart' ? viewInsertChart() : viewInsertTable()); }
    function blocApercuG() {
      if (sg.chargement) return '<div class="dm-qr-attente" role="status"><span class="dm-qr-spin" aria-hidden="true"></span>Exécution dans Query…</div>';
      if (sg.erreur) return '<div class="dm-qr-erreur" role="alert">' + esc(sg.erreur) + '</div>';
      var a = sg.apercu;
      if (!a) return '<p class="dm-qr-aide">L’aperçu exécute le graphique avec ces réglages et le convertit en graphique Trame ; rien n’est encore inséré.</p>';
      var served = Object.keys(a.served || {}).map(function (k) { return (k ? k + ' ' : '') + frDay(a.served[k]); });
      var warn = (a.warnings || []).map(function (w) { return '<li>' + esc(w) + '</li>'; }).join('');
      if (a.refus) return (warn ? '<ul class="dm-qr-avert">' + warn + '</ul>' : '') + '<div class="dm-qr-erreur" role="alert"><strong>Pas d’équivalent dans Trame.</strong> ' + esc(a.refus) + '</div>';
      var c = a.element.content, n = (c.slices || []).length;
      var meta = '<p class="dm-qr-meta">Graphique Trame en ' + esc(TYPES_TRAME[c.chartType] || c.chartType) + ' · ' +
        (n ? plural(n, 'part') : plural(c.series.length, 'série')) + (served.length ? ' · servi au ' + esc(served.slice(0, 4).join(', ')) + (served.length > 4 ? '…' : '') : '') +
        (a.requested ? ' · demandé au ' + frDay(a.requested) : '') + (a.fromCache ? ' · déjà lu' : '') + '</p>';
      var notes = (a.notes || []).map(function (w) { return '<li>' + esc(w) + '</li>'; }).join('');
      return meta + (warn ? '<ul class="dm-qr-avert">' + warn + '</ul>' : '') + '<div class="dm-qr-graph" data-apercu-graphique></div>' +
        (notes ? '<ul class="dm-qr-notes">' + notes + '</ul>' : '');
    }
    function viewInsertChart() {
      if (!sg.banque) {
        return sg.erreurBanque ? '<div class="dm-qr-erreur" role="alert">' + esc(sg.erreurBanque) + ' <button type="button" class="dm-xl-btn" data-act="banque-g">Réessayer</button></div>'
          : '<div class="dm-qr-attente" role="status"><span class="dm-qr-spin" aria-hidden="true"></span>Lecture des graphiques de Query…</div>';
      }
      var r = sg.choisie, s = slideCourante();
      var droite = !r ? '<div class="dm-qr-vide dm-qr-vide--grand"><p>Choisissez un graphique Visualize de Query.</p><p class="dm-qr-aide">Il devient un graphique Trame : rendu et exporté par Trame, relié à Query pour l’actualisation.</p>' +
        (ctx.page ? '<a class="dm-xl-btn" href="' + esc(lienQuery('', 'chart').replace(/\?viz=$/, '')) + '" target="_blank" rel="noopener">Ouvrir Visualize</a>' : '') + '</div>'
        : '<div class="dm-qr-fiche"><div class="dm-qr-fiche__tete"><div><h3>' + esc(r.name) + '</h3><p class="dm-qr-aide">' + esc(r.groupe || 'Autres') + ' · ' + esc(TYPES_VIZ[r.type] || 'graphique à terminer') +
          (r.reference ? ' · graphique de référence' : '') + (r.description ? ' · ' + esc(r.description) : '') + '</p></div>' +
          (lienQuery(r.id, 'chart') ? '<a class="dm-xl-btn dm-xl-btn--ghost" href="' + esc(lienQuery(r.id, 'chart')) + '" target="_blank" rel="noopener">Ouvrir dans Query</a>' : '') + '</div>' +
          blocParams(sg, true) + blocApercuG() + '</div>';
      var pret = r && sg.apercu && !sg.chargement && !sg.erreur && !sg.apercu.refus && sg.apercu.element;
      return '<div class="dm-qr-insert"><aside class="dm-qr-banque"><input type="search" class="dm-qr-recherche" data-act="filtre-g" placeholder="Rechercher un graphique" value="' + esc(sg.filtre) + '" aria-label="Rechercher un graphique">' +
        '<div class="dm-qr-arbre">' + arbreG() + '</div></aside><section class="dm-qr-droite">' + droite + '</section></div>' +
        '<div class="dm-qr-pied"><span class="dm-qr-aide">' + (s ? 'Insertion sur la slide ' + slideNumero(s.slideId) : 'Aucune slide sélectionnée') + '</span>' +
        '<button type="button" class="dm-xl-btn" data-act="close">Annuler</button>' +
        '<button type="button" class="dm-xl-btn dm-xl-btn--primary" data-act="inserer-g"' + (pret && s && !busy ? '' : ' disabled') + '>Insérer le graphique</button></div>';
    }
    function dessinerApercuG() {
      var host = box.querySelector('[data-apercu-graphique]');
      if (!host || !sg.apercu || !sg.apercu.element || !ctx.renderPreview) return;
      var s = slideCourante(), el = JSON.parse(JSON.stringify(sg.apercu.element));
      el.layout = { x: 0.03, y: 0.04, width: 0.94, height: 0.92, rotation: 0 };
      var slide = Object.assign({}, s || {}, { slideId: 'apercu-query', elements: [el] });
      try { host.appendChild(ctx.renderPreview(slide, Math.max(320, Math.min(520, (host.clientWidth || 560) - 24)))); } catch (e) { host.textContent = 'Aperçu indisponible : ' + message(e); }
    }
    function viewInsertTable() {
      if (!state.banque) {
        return state.erreurBanque ? '<div class="dm-qr-erreur" role="alert">' + esc(state.erreurBanque) + ' <button type="button" class="dm-xl-btn" data-act="banque">Réessayer</button></div>'
          : '<div class="dm-qr-attente" role="status"><span class="dm-qr-spin" aria-hidden="true"></span>Lecture des requêtes de Query…</div>';
      }
      var r = state.choisie, s = slideCourante();
      var droite = !r ? '<div class="dm-qr-vide dm-qr-vide--grand"><p>Choisissez une requête de Query.</p><p class="dm-qr-aide">Si elle n’existe pas, créez-la dans Query puis revenez ici.</p>' +
        (ctx.page ? '<a class="dm-xl-btn" href="' + esc(ctx.page) + '" target="_blank" rel="noopener">Ouvrir Query</a>' : '') + '</div>'
        : '<div class="dm-qr-fiche"><div class="dm-qr-fiche__tete"><div><h3>' + esc(r.name) + '</h3><p class="dm-qr-aide">' + esc(r.groupe || 'Autres') + (r.reference ? ' · requête de référence' : '') +
          (r.description ? ' · ' + esc(r.description) : '') + '</p></div>' + (lienQuery(r.id) ? '<a class="dm-xl-btn dm-xl-btn--ghost" href="' + esc(lienQuery(r.id)) + '" target="_blank" rel="noopener">Ouvrir dans Query</a>' : '') + '</div>' +
          blocParams(state, false) + blocApercu() + '</div>';
      var pret = r && state.apercu && !state.chargement && !state.erreur && state.apercu.n_rows <= state.apercu.lignesMax && state.cols.some(function (c) { return c.garder; }) && state.cle.length;
      return '<div class="dm-qr-insert"><aside class="dm-qr-banque"><input type="search" class="dm-qr-recherche" data-act="filtre" placeholder="Rechercher une requête" value="' + esc(state.filtre) + '" aria-label="Rechercher une requête">' +
        '<div class="dm-qr-arbre">' + arbre() + '</div></aside><section class="dm-qr-droite">' + droite + '</section></div>' +
        '<div class="dm-qr-pied"><span class="dm-qr-aide">' + (s ? 'Insertion sur la slide ' + slideNumero(s.slideId) : 'Aucune slide sélectionnée') + '</span>' +
        '<button type="button" class="dm-xl-btn" data-act="close">Annuler</button>' +
        '<button type="button" class="dm-xl-btn dm-xl-btn--primary" data-act="inserer"' + (pret && s && !busy ? '' : ' disabled') + '>Insérer le tableau</button></div>';
    }

    /* --- objets reliés ----------------------------------------------------------------------------------------- */
    function verifierVersions() {
      var items = collect(project());
      var ids = items.filter(function (x) { return x.link.kind !== 'chart'; }).map(function (x) { return x.link.source.id; });
      var gids = items.filter(function (x) { return x.link.kind === 'chart'; }).map(function (x) { return x.link.source.id; });
      if (!(ids.length || gids.length) || !ctx.adapter.versions) return;
      ctx.adapter.versions(ids, gids).then(function (v) {
        var req = v && v.requetes ? v.requetes : v || {}, gr = (v && v.graphiques) || {};   // ancien serveur : requêtes seules
        Object.keys(req).forEach(function (k) { versions[k] = req[k] ? req[k].revision : null; });
        Object.keys(gr).forEach(function (k) { versionsG[k] = gr[k] ? gr[k].revision : null; });
        render();
      }, function () { /* lecture facultative */ });
    }
    function etat(x) {
      var chart = x.link.kind === 'chart', lr = x.link.lastRefresh, v = (chart ? versionsG : versions)[x.link.source.id];
      if (v === null) return { status: 'warning', texte: (chart ? 'Graphique supprimé' : 'Requête supprimée') + ' dans Query : l’objet s’actualise toujours avec sa copie.' };
      if (v && v !== x.link.source.revision) return { status: 'warning', texte: 'Nouvelle version dans Query.', nouvelle: true };
      if (!lr) return { status: 'neutral', texte: 'Jamais actualisé.' };
      return lr.status === 'ok' ? { status: 'ok', texte: 'À jour de sa dernière lecture.' } : { status: 'warning', texte: lr.warnings.join(' ; ') };
    }
    function resumeParams(p) {
      var f = p.fonds === 'presentation' ? 'fonds de la slide' : p.fonds === 'requete' ? 'fonds de la requête' : p.fonds === 'tous' ? 'tous les fonds' : p.fonds.join(', ');
      var d = p.asOf === 'presentation' ? 'date de la présentation' : p.asOf === 'requete' ? 'date de la requête' : frDay(p.asOf);
      return f + ' · ' + d;
    }
    function viewList() {
      var items = collect(project());
      if (!items.length) return '<div class="dm-qr-vide dm-qr-vide--grand"><p>Aucun objet relié à Query dans cette présentation.</p><button type="button" class="dm-xl-btn dm-xl-btn--primary" data-act="vue-insert">Insérer depuis Query</button></div>';
      return '<div class="dm-qr-liste__tete"><p class="dm-qr-aide">Les valeurs sont enregistrées dans la présentation ; Query n’est lu qu’à l’actualisation.</p>' +
        '<button type="button" class="dm-xl-btn dm-xl-btn--primary" data-act="tout"' + (busy ? ' disabled' : '') + '>Tout actualiser</button></div><ul class="dm-qr-liste">' +
        items.map(function (x) {
          var e = etat(x), lr = x.link.lastRefresh, served = lr ? Object.keys(lr.served).map(function (k) { return (k ? k + ' ' : '') + frDay(lr.served[k]); }) : [];
          var orph = (x.link.free && x.link.free.orphans) || [];
          return '<li class="dm-qr-item" data-el="' + esc(x.element.elementId) + '"><span class="dm-xl-dot dm-xl-dot--' + e.status + '" aria-hidden="true"></span>' +
            '<div class="dm-qr-item__corps"><p class="dm-qr-item__titre"><button type="button" class="dm-qr-lien" data-act="montrer" data-el="' + esc(x.element.elementId) + '">Slide ' + (x.index + 1) + ' · ' + esc(x.element.name || x.link.source.name) + '</button>' + verrou(x.link.protection) + '</p>' +
            '<p class="dm-qr-aide">' + (x.link.kind === 'chart' ? 'Graphique Visualize ' : 'Requête ') + esc(x.link.source.name) + (x.link.source.dossier ? ' (' + esc(x.link.source.dossier) + ')' : '') + ' · ' + esc(resumeParams(x.link.params)) + '</p>' +
            '<p class="dm-qr-aide">' + (lr ? 'Actualisé le ' + frStamp(lr.at) + ' · ' + (x.link.kind === 'chart' ? plural(lr.rows, x.element.content && x.element.content.chartType === 'scatter' ? 'point' : 'catégorie') : plural(lr.rows, 'ligne')) + (served.length ? ' · servi au ' + esc(served.slice(0, 3).join(', ')) : '') : '') + '</p>' +
            '<p class="dm-qr-etat dm-qr-etat--' + e.status + '">' + esc(e.texte) + '</p>' +
            (orph.length ? '<details class="dm-qr-orph"><summary>' + plural(orph.length, 'saisie sans ligne', 'saisies sans ligne') + '</summary><ul>' + orph.map(function (o, i) {
              var t = Object.keys(o.cells).map(function (k) { return o.cells[k].value; }).filter(function (v) { return v !== '' && v !== null; }).join(' · ');
              return '<li><strong>' + esc(o.label || o.key) + '</strong> : ' + esc(t) + ' <span class="dm-qr-aide">(sortie le ' + frDay(o.since) + ')</span> <button type="button" class="dm-qr-lien" data-act="oublier" data-el="' + esc(x.element.elementId) + '" data-i="' + i + '">Supprimer</button></li>';
            }).join('') + '</ul></details>' : '') +
            (x.link.kind === 'chart' ? '' : (function (b) {
              var champ = function (k, l) { return '<label>' + l + ' <input type="color" data-bande="' + k + '" value="' + esc((b && b[k]) || '#FFFFFF') + '"></label>'; };
              return '<details class="dm-qr-bandes"' + (b ? ' data-actives' : '') + '><summary>Bandes de couleur</summary>' + champ('impaire', 'Lignes impaires') + champ('paire', 'Lignes paires') +
                '<button type="button" class="dm-xl-btn" data-act="bandes" data-el="' + esc(x.element.elementId) + '">Appliquer</button>' +
                (b ? '<button type="button" class="dm-xl-btn dm-xl-btn--ghost" data-act="bandes-non" data-el="' + esc(x.element.elementId) + '">Retirer</button>' : '') + '</details>';
            })(x.link.bandes)) +
            '</div>' +
            '<div class="dm-qr-item__actions"><button type="button" class="dm-xl-btn" data-act="actualiser" data-el="' + esc(x.element.elementId) + '"' + (busy ? ' disabled' : '') + '>Actualiser</button>' +
            (e.nouvelle ? '<button type="button" class="dm-xl-btn dm-xl-btn--primary" data-act="reprendre" data-el="' + esc(x.element.elementId) + '"' + (busy ? ' disabled' : '') + '>Reprendre la nouvelle version</button>' : '') +
            (lienQuery(x.link.source.id, x.link.kind) ? '<a class="dm-xl-btn dm-xl-btn--ghost" href="' + esc(lienQuery(x.link.source.id, x.link.kind)) + '" target="_blank" rel="noopener">Modifier dans Query</a>' : '') +
            (aDelier === x.element.elementId ? '<div class="dm-qr-confirme" role="alert"><p>Une fois délié, l’objet garde ses valeurs MANDATES et elles deviennent lisibles par l’assistant IA.</p>' +
              '<button type="button" class="dm-xl-btn" data-act="delier-non">Annuler</button> <button type="button" class="dm-xl-btn dm-xl-btn--primary" data-act="delier-oui" data-el="' + esc(x.element.elementId) + '">Délier</button></div>' :
            '<button type="button" class="dm-xl-btn dm-xl-btn--ghost" data-act="delier" data-el="' + esc(x.element.elementId) + '"' + (busy ? ' disabled' : '') + '>Délier</button>') + '</div></li>';
        }).join('') + '</ul>';
    }

    function render() {
      if (destroyed) return;
      var n = collect(project()).length;
      var actif = document.activeElement, focusSel = actif && box.contains(actif) && actif.getAttribute('data-p') ? '[data-p="' + actif.getAttribute('data-p') + '"]'
        : actif && box.contains(actif) && actif.getAttribute('data-pg') ? '[data-pg="' + actif.getAttribute('data-pg') + '"]'
        : actif && box.contains(actif) && (actif.getAttribute('data-act') === 'filtre' || actif.getAttribute('data-act') === 'filtre-g') ? '[data-act="' + actif.getAttribute('data-act') + '"]'
        : actif && box.contains(actif) && actif.getAttribute('data-col') ? '[data-col="' + actif.getAttribute('data-col') + '"][data-f="' + actif.getAttribute('data-f') + '"]'
        : actif && box.contains(actif) && actif.getAttribute('data-libre') ? '[data-libre="' + actif.getAttribute('data-libre') + '"]' : null;
      var pos = actif && typeof actif.selectionStart === 'number' ? actif.selectionStart : null;
      box.innerHTML = '<div class="dm-qr-tete"><h2>Query</h2><div class="dm-qr-onglets" role="tablist">' +
        '<button type="button" role="tab" aria-selected="' + (view === 'insert') + '" data-act="vue-insert">Insérer</button>' +
        '<button type="button" role="tab" aria-selected="' + (view === 'list') + '" data-act="vue-list">Objets reliés' + (n ? ' (' + n + ')' : '') + '</button></div>' +
        '<button type="button" class="dm-xl-close" data-act="close" title="Fermer (Échap)" aria-label="Fermer">×</button></div>' +
        '<div class="dm-qr-corps">' + (view === 'insert' ? viewInsert() : viewList()) + '</div>';
      if (view === 'insert' && genre === 'chart') dessinerApercuG();
      if (focusSel) {
        var f = box.querySelector(focusSel);
        if (f) { f.focus(); if (pos !== null && typeof f.setSelectionRange === 'function' && f.type !== 'date' && f.type !== 'checkbox') try { f.setSelectionRange(pos, pos); } catch (e) { /* ignoré */ } }
      }
    }

    /* --- actions ----------------------------------------------------------------------------------------------- */
    function choisir(id) {
      var r = (state.banque.requetes || []).filter(function (x) { return x.id === id; })[0];
      if (!r) return;
      state.choisie = r; state.params = paramsDefaut(); state.apercu = null; state.erreur = null; state.cols = []; state.cle = []; state.libres = [];
      render();
      ctx.adapter.requete ? ctx.adapter.requete(id).then(function (full) { if (state.choisie && state.choisie.id === id) { state.choisie = Object.assign({}, r, { query: full.query }); render(); } }, function () { /* fiche facultative */ }) : null;
    }
    function apercu(forcer) {
      var body;
      try { body = { requeteId: state.choisie.id, params: paramsEnvoyes(), contexte: contexte(project(), slideCourante()), forcer: !!forcer }; }
      catch (e) { state.erreur = message(e); render(); return; }
      state.chargement = true; state.erreur = null; render();
      var id = state.choisie.id;
      ctx.adapter.apercu(body).then(function (a) {
        if (destroyed || !state.choisie || state.choisie.id !== id) return;
        state.chargement = false; state.apercu = a; preparerColonnes(a); render();
      }, function (e) { if (destroyed) return; state.chargement = false; state.apercu = null; state.erreur = message(e); render(); });
    }
    function inserer() {
      var s = slideCourante();
      if (!s || busy) return;
      var body;
      try {
        body = { requeteId: state.choisie.id, params: paramsEnvoyes(), contexte: contexte(project(), s), cle: state.cle.slice(),
          colonnes: state.cols.filter(function (c) { return c.garder; }).map(function (c) { return { col: c.col, header: c.header }; }), libres: state.libres.slice() };
      } catch (e) { ctx.toast(message(e), 'warning'); return; }
      busy = true; render();
      ctx.adapter.tableau(body).then(function (el) {
        busy = false;
        if (destroyed) return;
        var slideId = s.slideId;
        var res = ctx.commit('query:inserer', function (draft) {
          var f = U.findSlide(draft, slideId);
          if (!f) return U.fail(DM.contracts.ERROR_CODES.NOT_FOUND, 'Slide introuvable.');
          f.slide.elements.push(el);
        }, { select: { slideId: slideId, elementId: el.elementId } });
        if (res && res.ok === false) { ctx.toast(res.message || 'Insertion refusée.', 'warning'); render(); return; }
        ctx.toast('Tableau inséré depuis Query (« ' + state.choisie.name + ' »).', 'success');
        close();
      }, function (e) { busy = false; ctx.toast(message(e), 'warning', { duration: 7000 }); render(); });
    }
    function choisirG(id) {
      var r = (sg.banque.graphiques || []).filter(function (x) { return x.id === id; })[0];
      if (!r) return;
      sg.choisie = r; sg.params = paramsDefaut(); sg.apercu = null; sg.erreur = null;
      render();
      if (r.type) apercuG(false);   // un graphique s'apprécie à l'œil : aperçu lancé d'office
    }
    function apercuG(forcer) {
      var body;
      try { body = { graphiqueId: sg.choisie.id, params: paramsEnvoyes(sg.params), contexte: contexte(project(), slideCourante()), forcer: !!forcer }; }
      catch (e) { sg.erreur = message(e); render(); return; }
      sg.chargement = true; sg.erreur = null; render();
      var id = sg.choisie.id;
      ctx.adapter.apercuGraphique(body).then(function (a) {
        if (destroyed || !sg.choisie || sg.choisie.id !== id) return;
        sg.chargement = false; sg.apercu = a; render();
      }, function (e) { if (destroyed) return; sg.chargement = false; sg.apercu = null; sg.erreur = message(e); render(); });
    }
    function insererG() {
      var s = slideCourante();
      if (!s || busy) return;
      var body;
      try { body = { graphiqueId: sg.choisie.id, params: paramsEnvoyes(sg.params), contexte: contexte(project(), s) }; }
      catch (e) { ctx.toast(message(e), 'warning'); return; }
      busy = true; render();
      ctx.adapter.graphique(body).then(function (el) {
        busy = false;
        if (destroyed) return;
        var slideId = s.slideId;
        var res = ctx.commit('query:inserer-graphique', function (draft) {
          var f = U.findSlide(draft, slideId);
          if (!f) return U.fail(DM.contracts.ERROR_CODES.NOT_FOUND, 'Slide introuvable.');
          f.slide.elements.push(el);
        }, { select: { slideId: slideId, elementId: el.elementId } });
        if (res && res.ok === false) { ctx.toast(res.message || 'Insertion refusée.', 'warning'); render(); return; }
        ctx.toast('Graphique inséré depuis Query (« ' + sg.choisie.name + ' »).', 'success');
        close();
      }, function (e) { busy = false; ctx.toast(message(e), 'warning', { duration: 7000 }); render(); });
    }
    function remplacer(elementId, avant, nouveau, raison) {
      return ctx.commit(raison, function (draft) {
        var loc = U.findElement(draft, elementId);
        if (!loc) return U.fail(DM.contracts.ERROR_CODES.NOT_FOUND, 'Objet introuvable.');
        if (JSON.stringify(loc.element) !== avant) return U.fail(DM.contracts.ERROR_CODES.INVALID_VALUE, 'L’objet a changé pendant la lecture de Query : relancez l’actualisation.');
        var e = loc.element;
        e.content = nouveau.content; e.queryLink = nouveau.queryLink;
        e.style = nouveau.style;
      });
    }
    function actualiser(elementIds, reprendre) {
      if (busy) return;
      var reste = elementIds.slice(), ok = 0, refus = [], gsmRefuse = false;
      busy = true; render();
      (function suivant() {
        if (destroyed) return;
        var id = reste.shift();
        if (!id) {
          busy = false;
          if (refus.length) ctx.toast(refus.join(' ; '), 'warning', { duration: 9000 });
          else ctx.toast(plural(ok, 'objet actualisé', 'objets actualisés') + '.', 'success');
          render(); return;
        }
        var loc = U.findElement(project(), id);
        if (!loc) { suivant(); return; }
        var avant = JSON.stringify(loc.element), nom = loc.element.name || loc.element.queryLink.source.name;
        if (gsmRefuse && loc.element.queryLink.protection) { refus.push(nom + ' : données MANDATES non actualisées'); suivant(); return; }
        ctx.adapter.actualiser({ element: loc.element, contexte: contexte(project(), loc.slide), reprendre: !!reprendre, forcer: true }).then(function (r) {
          var res = remplacer(id, avant, r.element, reprendre ? 'query:reprendre' : 'query:actualiser');
          if (res && res.ok === false) refus.push(nom + ' : ' + (res.message || 'refusé'));
          else { ok += 1; if (reprendre) (r.element.queryLink.kind === 'chart' ? versionsG : versions)[r.element.queryLink.source.id] = r.element.queryLink.source.revision; }
          suivant();
        }, function (e) {
          if (e && e.annule) gsmRefuse = true;                      // une seule demande pour toute la série
          refus.push(nom + ' : ' + (e && e.annule ? 'données MANDATES non actualisées' : message(e))); suivant();
        });
      })();
    }
    function delier(elementId) {
      var res = ctx.commit('query:delier', function (draft) {
        var loc = U.findElement(draft, elementId);
        if (!loc) return U.fail(DM.contracts.ERROR_CODES.NOT_FOUND, 'Objet introuvable.');
        delete loc.element.queryLink;
      });
      if (res && res.ok === false) ctx.toast(res.message || 'Refusé.', 'warning');
      else ctx.toast('Objet délié de Query : ses valeurs restent, il ne s’actualise plus.', 'info');
      render();
    }
    /* Bandes par rang, reposées à chaque actualisation. « Retirer » arrête la reprise ; les fonds en place restent. */
    function bandes(elementId, poser) {
      var item = box.querySelector('.dm-qr-item[data-el="' + elementId + '"]');
      var lire = function (k) { return item.querySelector('[data-bande="' + k + '"]').value.toUpperCase(); };
      var b = poser ? { paire: lire('paire'), impaire: lire('impaire') } : null;
      var res = ctx.commit('query:bandes', function (draft) {
        var loc = U.findElement(draft, elementId);
        if (!loc || !loc.element.queryLink) return U.fail(DM.contracts.ERROR_CODES.NOT_FOUND, 'Objet introuvable.');
        if (b) { loc.element.queryLink.bandes = b; poserBandes(loc.element); } else delete loc.element.queryLink.bandes;
      });
      if (res && res.ok === false) ctx.toast(res.message || 'Refusé.', 'warning');
      render();
    }
    function oublier(elementId, i) {
      ctx.commit('query:orpheline', function (draft) {
        var loc = U.findElement(draft, elementId);
        if (!loc || !loc.element.queryLink) return U.fail(DM.contracts.ERROR_CODES.NOT_FOUND, 'Objet introuvable.');
        loc.element.queryLink.free.orphans.splice(i, 1);
      });
      render();
    }

    box.addEventListener('click', function (ev) {
      var t = ev.target.closest('[data-act]');
      if (!t || !box.contains(t) || t.disabled) return;
      var act = t.getAttribute('data-act'), el = t.getAttribute('data-el');
      if (act === 'close') close();
      else if (act === 'vue-insert') { view = 'insert'; render(); charger(); }
      else if (act === 'genre') { genre = t.getAttribute('data-g') === 'chart' ? 'chart' : 'table'; render(); charger(); }
      else if (act === 'banque-g') { sg.banque = null; render(); chargerBanqueG(); }
      else if (act === 'groupe-g') { var gg = t.getAttribute('data-g'); sg.ouverts[gg] = !sg.ouverts[gg]; render(); }
      else if (act === 'choisir-g') choisirG(t.getAttribute('data-id'));
      else if (act === 'apercu-g') apercuG(!!sg.apercu);
      else if (act === 'inserer-g') insererG();
      else if (act === 'vue-list') { view = 'list'; render(); verifierVersions(); }
      else if (act === 'banque') { state.banque = null; render(); chargerBanque(); }
      else if (act === 'groupe') { var g = t.getAttribute('data-g'); state.ouverts[g] = !state.ouverts[g]; render(); }
      else if (act === 'choisir') choisir(t.getAttribute('data-id'));
      else if (act === 'apercu') apercu(!!state.apercu);
      else if (act === 'ajouter-libre') { state.libres.push(state.libres.length ? 'Colonne ' + (state.libres.length + 1) : 'Commentaire'); render(); }
      else if (act === 'retirer-libre') { state.libres.splice(+t.getAttribute('data-i'), 1); render(); }
      else if (act === 'inserer') inserer();
      else if (act === 'tout') actualiser(collect(project()).map(function (x) { return x.element.elementId; }), false);
      else if (act === 'actualiser') actualiser([el], false);
      else if (act === 'reprendre') actualiser([el], true);
      else if (act === 'delier') {
        var vise = U.findElement(project(), el);
        if (vise && vise.element.queryLink && vise.element.queryLink.protection) { aDelier = el; render(); } else delier(el);
      }
      else if (act === 'delier-oui') { aDelier = null; delier(el); }
      else if (act === 'delier-non') { aDelier = null; render(); }
      else if (act === 'bandes') bandes(el, true);
      else if (act === 'bandes-non') bandes(el, false);
      else if (act === 'oublier') oublier(el, +t.getAttribute('data-i'));
      else if (act === 'montrer') { var loc = U.findElement(project(), el); if (loc && ctx.select) { ctx.select(loc.slide.slideId, el); close(); } }
    });
    box.addEventListener('input', function (ev) {
      var t = ev.target;
      if (t.getAttribute('data-act') === 'filtre') { state.filtre = t.value; render(); return; }
      if (t.getAttribute('data-act') === 'filtre-g') { sg.filtre = t.value; render(); return; }
      var pg = t.getAttribute('data-pg');
      if (pg === 'fondsTexte' || pg === 'dateTexte') { sg.params[pg] = t.value; return; }
      var p = t.getAttribute('data-p');
      if (p === 'fondsTexte' || p === 'dateTexte') { state.params[p] = t.value; return; }
      var i = t.getAttribute('data-col');
      if (i !== null && t.getAttribute('data-f') === 'header') { state.cols[+i].header = t.value; return; }
      var l = t.getAttribute('data-libre');
      if (l !== null) state.libres[+l] = t.value;
    });
    box.addEventListener('change', function (ev) {
      var t = ev.target, p = t.getAttribute('data-p'), pg = t.getAttribute('data-pg');
      if (pg === 'fonds' || pg === 'asOf') {
        sg.params[pg] = t.value; sg.apercu = null; sg.erreur = null; render();
        if ((pg === 'fonds' && t.value !== 'liste') || (pg === 'asOf' && t.value !== 'date')) apercuG(false);
        return;
      }
      if (pg === 'dateTexte' || pg === 'fondsTexte') { sg.params[pg] = t.value; sg.apercu = null; render(); return; }
      if (p === 'fonds' || p === 'asOf') { state.params[p] = t.value; state.apercu = null; state.erreur = null; render(); return; }
      if (p === 'dateTexte' || p === 'fondsTexte') { state.params[p] = t.value; state.apercu = null; render(); return; }
      var i = t.getAttribute('data-col'), f = t.getAttribute('data-f');
      if (i === null) { if (t.getAttribute('data-libre') !== null) render(); return; }
      var c = state.cols[+i];
      if (f === 'garder') c.garder = t.checked;
      else if (f === 'cle') {
        if (t.checked && state.cle.indexOf(c.col) === -1) state.cle.push(c.col);
        if (!t.checked) state.cle = state.cle.filter(function (k) { return k !== c.col; });
        if (state.cle.length > 3) state.cle.shift();
      } else if (f === 'header') c.header = t.value;
      render();
    });

    render();
    if (view === 'insert') charger(); else verifierVersions();
    var first = box.querySelector(view === 'insert' ? '.dm-qr-recherche, [data-act="close"]' : '[data-act="close"]');
    if (first) setTimeout(function () { if (!destroyed && first.isConnected) first.focus(); }, 0);
    return { close: close, refresh: function () { if (!destroyed) render(); } };
  }

  DM.queryAutomation = { open: open, lockViolation: lockViolation, collect: collect, contexte: contexte, poserBandes: poserBandes, refreshAll: refreshAll };
})(window.DeckMaker = window.DeckMaker || {});
