/* Trame : branchement des modules du POC Deck Maker (Workspace, panneaux, catalogue) sur Trame.

   Remplace l'assemblage local du POC (INTEGRATION/app.js) : le projet vient de /api/projets et y
   est enregistré, le catalogue des séries vient du DataLoader (/api/donnees/catalogue), et les
   intentions des modules (sortie, modèle, choix d'une donnée) sont prises en charge ici.
   Dépend de : base.html (api, showToast), trame.js (Trame.auteur), contrats.js et des modules. */
(function () {
    'use strict';
    const DM = window.DeckMaker, C = DM.contracts, U = DM.utils, EV = C.EVENTS;
    const SEP = '|';
    // TASK 34/45 : catalogue partagé ; les couleurs récentes par destination restent locales.
    if (DM.workspace && DM.workspace.colorPalette) DM.workspace.colorPalette.connectCatalog({
        load: () => api('GET', '/themes'),
        save: c => api('PUT', '/themes', {catalog: c, base: c.revision}),
        addPipette: color => api('POST', '/themes/pipette', {color}),
        removePipette: color => api('DELETE', '/themes/pipette/' + encodeURIComponent(String(color || '').replace(/^#/, ''))),
        savePalettes: (base, pipette, customPalettes) => api('PUT', '/themes/palettes-couleurs', {base, pipette, customPalettes})
    });

    // -- catalogue des séries (chargé une fois par page, gardé en cache par le serveur) -------

    let catalogue = null;
    const seriesParId = {}, universParId = {};
    const cacheCatalogue = DM.catalogNavigation.createCache(forcer =>
        api('GET', '/donnees/catalogue' + (forcer ? '?forcer=true' : '')));
    function chargerCatalogue(forcer) {
        catalogue = cacheCatalogue.load(!!forcer).then(c => {
            // Registre intégral : une ancienne liaison reste résoluble, même hors de la vue courante.
            c.series.forEach(s => { seriesParId[s.seriesId] = s; });
            c.universes.forEach(u => { universParId[u.universeId] = u; });
            if (forcer) document.dispatchEvent(new Event('trame:verification-sources'));
            return c;
        });
        return catalogue;
    }

    // Une série reliée mais absente du catalogue (pas encore chargé, ou retirée du DataLoader)
    // garde une fiche minimale tirée de son identifiant « univers|ticker|champ ».
    function fiche(seriesId) {
        if (seriesParId[seriesId]) return seriesParId[seriesId];
        const morceaux = String(seriesId || '').split(SEP);
        if (morceaux.length !== 3) return null;
        return {seriesId, ticker: morceaux[1], field: morceaux[2], label: `${morceaux[1]} · ${morceaux[2]}`,
            description: catalogue ? 'Série absente du catalogue actuel du DataLoader.' : 'Catalogue en cours de chargement…',
            universeId: morceaux[0], isMock: false, samplePoints: [],
            metadata: {updateFrequency: null, observationFrequency: null, coverageStart: null, coverageEnd: null,
                lastRefreshAt: null, currency: null, unit: null, source: `DataLoader · ${morceaux[0]} · ${morceaux[2]}`, dataStatus: 'unknown'}};
    }
    const lookup = {
        getSeries: fiche,
        getUniverse: id => universParId[id] || (id ? {universeId: id, label: id, description: null, isMock: false, seriesCount: 0,
            lastUpdateAt: null, coverageStart: null, coverageEnd: null, updateStatus: 'unknown'} : null),
    };

    const points = (seriesId, n) =>
        api('GET', `/donnees/points?serie=${encodeURIComponent(seriesId)}&n=${n}&periodicite=mensuelle`).then(r => r.points);

    // Phase 5 : historique brut d'une série pour la sidebar des tableaux (dates des cellules), gardé quelques minutes ;
    // `relire` (début de chaque opération de la sidebar) force une nouvelle lecture ; un échec n'est pas gardé.
    const DUREE_POINTS = 10 * 60 * 1000;
    const historiques = new Map();
    // P7-12 (SEC-02) : une fois le Workspace monté, l'historique passe par le cache de calcul
    // (même fraîcheur de 10 min, conservation <= 24 h, purge « Vider le cache » et changement de nom).
    let cacheCalcul = null, cacheProjet = null;
    function historique(seriesId, relire, verification) {
        if (cacheCalcul) return cacheCalcul.history(cacheProjet, seriesId, () => {
            const lecture = api('GET', `/donnees/points?serie=${encodeURIComponent(seriesId)}&n=${DM.tableData.POINTS_LIMIT}&periodicite=brute`).then(r => r.points);
            return verification ? lecture : lecture.finally(() => {
                document.dispatchEvent(new CustomEvent('trame:verification-sources', {detail: seriesId}));
            });
        }, relire);
        const vu = historiques.get(seriesId);
        if (vu && !relire && Date.now() - vu.quand < DUREE_POINTS) return vu.promesse;
        const promesse = api('GET', `/donnees/points?serie=${encodeURIComponent(seriesId)}&n=${DM.tableData.POINTS_LIMIT}&periodicite=brute`).then(r => r.points);
        historiques.set(seriesId, {quand: Date.now(), promesse});
        promesse.catch(() => historiques.delete(seriesId));
        return promesse;
    }

    // Vrai si `fn` lève : sert à garder la page debout si un module refuse une intention.
    function ecouter(nom, intention, fn) {
        document.addEventListener(nom, e => {
            if (intention) e.preventDefault();
            Promise.resolve().then(() => fn(e.detail || {})).catch(echec);
        });
    }

    // -- largeur du panneau latéral (TASK 08) ------------------------------------------------
    // Préférence d'affichage de ce navigateur (localStorage), jamais écrite dans la présentation.
    // La largeur choisie est posée sur la zone principale du Workspace (--dm-workspace-panel-w) :
    // elle l'emporte sur la largeur par défaut (380 px) comme sur celle du choix des données.

    const CLE_LARGEUR = 'trame-largeur-panneau';
    const LARGEUR_MIN = 340, LARGEUR_MAX = 960;   // px ; 340 = largeur minimale prévue par les jetons du panneau
    const SLIDE_MIN = 360;                        // px laissés au moins à la zone de la slide
    const PAS = 16;                               // px par appui sur une flèche (× 4 avec Maj)

    function lireLargeur() {
        try {
            const n = Number(localStorage.getItem(CLE_LARGEUR));
            return localStorage.getItem(CLE_LARGEUR) !== null && Number.isFinite(n) && n > 0 ? n : null;
        } catch (e) { return null; }   // stockage indisponible : largeur par défaut
    }
    function ecrireLargeur(largeur) {
        try {
            if (largeur === null) localStorage.removeItem(CLE_LARGEUR);
            else localStorage.setItem(CLE_LARGEUR, String(Math.round(largeur)));
        } catch (e) { /* stockage indisponible : la largeur vaut pour cette page seulement */ }
    }

    function redimensionnable(principale, panneau) {
        if (!principale || !panneau) return;
        const poignee = document.createElement('div');
        poignee.className = 'atelier-poignee';
        poignee.tabIndex = 0;
        poignee.setAttribute('role', 'separator');
        poignee.setAttribute('aria-orientation', 'vertical');
        poignee.setAttribute('aria-label', 'Largeur du panneau latéral');
        poignee.title = 'Glisser pour changer la largeur du panneau ; double-clic : largeur d\'origine';
        panneau.appendChild(poignee);
        let voulue = lireLargeur();   // largeur choisie (px), ou null = largeur par défaut

        // borne haute : la slide garde au moins SLIDE_MIN à côté des miniatures
        const maxi = () => {
            const vignettes = principale.querySelector('.dm-workspace-thumbs');
            const place = principale.clientWidth - (vignettes ? vignettes.offsetWidth : 0) - SLIDE_MIN;
            return Math.max(LARGEUR_MIN, Math.min(LARGEUR_MAX, place));
        };
        const borner = l => Math.round(Math.min(maxi(), Math.max(LARGEUR_MIN, l)));

        // la préférence est conservée telle quelle ; seule la largeur affichée est bornée à la fenêtre actuelle
        function appliquer() {
            if (voulue === null) principale.style.removeProperty('--dm-workspace-panel-w');
            else principale.style.setProperty('--dm-workspace-panel-w', borner(voulue) + 'px');
            poignee.setAttribute('aria-valuemin', String(LARGEUR_MIN));
            poignee.setAttribute('aria-valuemax', String(maxi()));
            poignee.setAttribute('aria-valuenow', String(voulue === null ? Math.round(panneau.offsetWidth) : borner(voulue)));
        }
        function choisir(largeur) { voulue = borner(largeur); appliquer(); }

        poignee.addEventListener('pointerdown', e => {
            if (e.button !== 0) return;
            e.preventDefault();
            e.stopPropagation();
            const droite = principale.getBoundingClientRect().right;   // le panneau est la dernière colonne
            poignee.setPointerCapture(e.pointerId);
            principale.classList.add('atelier-redimension');            // pas d'animation pendant le glisser
            const bouger = ev => choisir(droite - ev.clientX);
            const finir = () => {
                poignee.removeEventListener('pointermove', bouger);
                poignee.removeEventListener('pointerup', finir);
                poignee.removeEventListener('pointercancel', finir);
                principale.classList.remove('atelier-redimension');
                ecrireLargeur(voulue);
            };
            poignee.addEventListener('pointermove', bouger);
            poignee.addEventListener('pointerup', finir);
            poignee.addEventListener('pointercancel', finir);
        });
        poignee.addEventListener('dblclick', () => { voulue = null; ecrireLargeur(null); appliquer(); });
        // clavier : la poignée garde ses touches, sinon le Workspace les appliquerait à l'élément sélectionné
        // (flèches = déplacement, Suppr = suppression). Seuls Tab, Échap et Ctrl+S remontent.
        poignee.addEventListener('keydown', e => {
            if (e.key === 'Tab' || e.key === 'Escape' || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's')) return;
            e.stopPropagation();
            const pas = e.shiftKey ? PAS * 4 : PAS;
            const actuelle = voulue === null ? panneau.offsetWidth : borner(voulue);
            const cible = { ArrowLeft: actuelle + pas, ArrowRight: actuelle - pas, Home: LARGEUR_MIN, End: maxi() }[e.key];
            if (cible === undefined) return;
            e.preventDefault();
            choisir(cible);
            ecrireLargeur(voulue);
        });
        window.addEventListener('resize', appliquer);
        appliquer();
    }

    // -- Workspace -----------------------------------------------------------------------

    let wsCourant = null;   // Assistant IA : instance du Workspace monté (TrameAtelier.courant)

    async function workspace(options) {
        const zone = options.racine, attente = options.attente;
        let projet;
        try {
            projet = await api('GET', '/projets/' + encodeURIComponent(options.projetId));
        } catch (e) {
            attente.innerHTML = `<div class="attente"><h2>Présentation indisponible</h2><p>${esc(e.message)}</p>
                <p><a class="btn btn-secondary" href="${window.TRAME_BASE_URL}/">Retour à l'accueil</a></p></div>`;
            return;
        }
        let base = (projet.trame || {}).revision || 0;   // révision ouverte : contrôle de conflit à l'enregistrement
        let exportCommentFormat = 'modern', exportCommentRevision = null;
        // Métadonnées du panneau Données : synchronisation indépendante du montage du Workspace.
        const pret = chargerCatalogue(true);
        pret.catch(() => null);   // Synchronisation en arrière-plan, sans attente du Workspace.

        async function enregistrer(copie) {
            const auteur = Trame.auteur() || await Trame.demanderAuteur();
            try {
                const enregistre = await api('PUT', '/projets/' + encodeURIComponent(copie.projectId), {projet: copie, auteur, base,
                    formulaSourceContract: (window.TRAME_CALCULATION_CAPABILITIES || {}).formulaSources, calculationContract: (window.TRAME_CALCULATION_CAPABILITIES || {}).contract});
                base = enregistre.trame.revision;
                document.title = `${enregistre.name} · Trame`;
                return U.ok(enregistre.updatedAt);
            } catch (e) {
                return U.fail(C.ERROR_CODES.UNKNOWN, e.message);
            }
        }

        attente.remove();
        // Phase 5 : panneau Données = sidebar V3 pour un tableau, panneau historique pour le reste (graphiques inchangés)
        let wsRef = null;
        const hote = {ws: () => wsRef,
            syntheticCatalog: () => api('GET', '/series-synthetiques'),
            saveSynthetic: (model, base) => api('PUT', '/series-synthetiques', {model, base}),
            catalog: forcer => chargerCatalogue(forcer), points: historique, series: id => seriesParId[id] || null};
        // P9-06 : graphiques → sidebar Données des graphiques (même hôte que les tableaux)
        const donnees = DM.panels.dataPanelRouter((racine, props) => DM.panels.createTableDataPanel(racine, props, hote),
            DM.panels.createChartDataPanel ? (racine, props) => DM.panels.createChartDataPanel(racine, props, hote) : null);
        // Aucun stockage sensible : configuration réservée aux bancs synthétiques, désactivée par défaut.
        // Purge à l'ouverture d'une nouvelle session d'onglet et au changement de nom saisi (SEC-03, SEC-06).
        const calculationCache = DM.calculationCache.create(Object.assign({purgeOnNewSession: true, author: Trame.auteur()},
            window.TRAME_SYNTHETIC_CACHE || {}));
        await calculationCache.hydrate(projet.projectId);
        cacheCalcul = calculationCache; cacheProjet = projet.projectId; historiques.clear();
        document.addEventListener('trame:auteur', e => { calculationCache.setAuthor((e.detail || {}).auteur || ''); });
        /* P10-02 : requêtes d'export interruptibles (AbortController du Workspace), suivi et annulation côté serveur.
           Le fichier n'est proposé au navigateur qu'une fois entièrement reçu ET si l'export n'a pas été annulé entre-temps
           (o.avantTelechargement, vérifié juste avant le clic de téléchargement). */
        const cheminExport = suite => window.TRAME_BASE_URL + '/api/projets/' + encodeURIComponent(projet.projectId) + suite;
        const exportRequete = async (suite, corps, o) => {
            const reponse = await fetch(cheminExport(suite), {method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(corps), signal: (o || {}).signal});
            if (!reponse.ok) {
                let detail = 'Erreur ' + reponse.status;
                try { detail = (await reponse.json()).detail || detail; } catch (e) { /* corps non JSON */ }
                const erreur = new Error(detail);
                erreur.status = reponse.status;
                erreur.annule = reponse.headers.get('X-Trame-Export') === 'annule';
                throw erreur;
            }
            return reponse;
        };
        const telecharger = async (reponse, defaut, o) => {
            const m = /filename\*=UTF-8''([^;]+)/.exec(reponse.headers.get('Content-Disposition') || '');
            const nom = m ? decodeURIComponent(m[1]) : defaut;
            const blob = await reponse.blob();   // interrompu par le même signal : jamais de fichier partiel
            if (o && o.avantTelechargement && !o.avantTelechargement()) return null;
            const url = URL.createObjectURL(blob);
            const lien = Object.assign(document.createElement('a'), {href: url, download: nom});
            document.body.appendChild(lien);
            lien.click();
            lien.remove();
            setTimeout(() => URL.revokeObjectURL(url), 60000);
            return nom;
        };
        const suiviExport = {
            statut: async id => {
                const r = await fetch(cheminExport('/exports/' + id), {cache: 'no-store'});
                return r.ok ? r.json() : r.status === 404 ? null : Promise.reject(new Error('Erreur ' + r.status));
            },
            annuler: async id => {
                const r = await fetch(cheminExport('/exports/' + id + '/annuler'), {method: 'POST'});
                if (!r.ok) throw new Error('Erreur ' + r.status);
                return r.json();
            }
        };
        // Donnée MANDATES refusée : mot de passe demandé, puis la même demande rejouée une fois.
        const apiQuery = (...a) => window.GsmSession ? GsmSession.avecJeton(() => api(...a)) : api(...a);
        const ws = DM.workspace.mount(zone, {
            project: projet, lookup, saver: enregistrer, freshImport: !!options.nouvelImport,
            calculationCache, calculationSources: {points:historique, series:id => seriesParId[id] || null, catalog: forcer => chargerCatalogue(forcer)},   // P11-36 : catalogue pour le benchmark
            comments: {
                author: () => Trame.auteur(),
                load: () => api('GET', '/projets/' + encodeURIComponent(projet.projectId) + '/commentaires'),
                change: body => api('PUT', '/projets/' + encodeURIComponent(projet.projectId) + '/commentaires', body)
            },
            // P9-12 : automatisation spéciale (lecture seule des classeurs Excel des emplacements autorisés du serveur)
            excel: {
                fichiers: () => api('GET', '/excel/fichiers'),
                inspecter: source => api('POST', '/excel/inspecter', {source}),
                lire: (source, objets) => api('POST', '/excel/lire', {source, objets})
            },
            // 09/12/2026 : objets Query (Query lu par le serveur Trame ; null = liaison coupée sur ce serveur)
            query: window.TRAME_QUERY_PAGE ? {
                page: window.TRAME_QUERY_PAGE,
                gsmOuvert: () => !!(window.GsmSession && GsmSession.jeton()),
                banque: () => api('GET', '/query/banque'),
                requete: id => api('GET', '/query/requetes/' + encodeURIComponent(id)),
                apercu: body => apiQuery('POST', '/query/apercu', body),
                tableau: body => apiQuery('POST', '/query/tableau', body),
                actualiser: body => apiQuery('POST', '/query/actualiser', body),
                versions: (ids, graphiques) => api('POST', '/query/versions', {ids, graphiques: graphiques || []}),
                // 10/12/2026, lot 2 : graphiques Visualize convertis en graphiques Trame natifs
                graphiques: () => api('GET', '/query/graphiques'),
                apercuGraphique: body => apiQuery('POST', '/query/graphique/apercu', body),
                graphique: body => apiQuery('POST', '/query/graphique', body)
            } : null,
            panelFactories: {data: donnees, customize: DM.panels.createCustomizePanel},
            // V310 : mode présentation (salle plein écran, fenêtre présentateur), sur la présentation en mémoire
            present: DM.presentation ? o => DM.presentation.ouvrir(o.project, {
                slideId: o.slideId, depuisDebut: o.fromStart, urlPresentateur: window.TRAME_BASE_URL + '/presentation/presentateur',
                onFermer: id => { if (id) ws.selectSlide(id); }
            }) : null,
            // slides modèles : bibliothèque (galerie, panier, versions) ; données du DataLoader relues avant l'insertion
            templateSource: sourceModeles,
            prepareTemplateSlides: preparerSlidesModeles,
            openTemplateEditor: sourceModeles ? tid => DM.slideTemplates.openEditor(sourceModeles, tid) : null,
            // projet de travail publié : il part à la corbeille (restaurable), retour à la bibliothèque sur l'accueil
            onTemplateWorkDone: async r => {
                try { await api('DELETE', '/projets/' + encodeURIComponent(r.projectId) + '?auteur=' + encodeURIComponent(Trame.auteur() || '')); }
                catch (e) { /* publication faite : le projet de travail reste simplement dans la liste */ }
                window.location.href = window.TRAME_BASE_URL + '/?vue=modeles';
            },
            // P6-21/P6-22 : vérificateur des statuts du mode Repérage (mêmes lectures que la sidebar, relues à neuf)
            automationStatus: onUpdate => DM.automationStatus.create({points: (id, relire) => historique(id, relire, true), series: id => seriesParId[id] || null, maxAge: DUREE_POINTS, onUpdate}),
            // P6-PDF-04 : export PDF de la révision ENREGISTRÉE (route active seulement après validation backend)
            exportPdf: window.TRAME_EXPORT_PDF === true ? Object.assign({
                controle: (masquees, o) => exportRequete('/export-pdf/controle', {revision: base, masquees, exportId: (o || {}).exportId}, o).then(r => r.json()),
                download: async (masquees, o) => telecharger(await exportRequete('/export.pdf', {revision: base, masquees, exportId: (o || {}).exportId}, o), 'presentation.pdf', o)
            }, suiviExport) : null,
            // P6-24 : export PowerPoint de la révision ENREGISTRÉE (route active seulement après validation backend)
            exportPptx: window.TRAME_EXPORT_PPTX === true ? Object.assign({
                setCommentFormat: format => { exportCommentFormat = format; exportCommentRevision = null; },
                analyse: async o => {
                    const report = await (await exportRequete('/export/rapport', {revision: base, commentFormat: exportCommentFormat, exportId: (o || {}).exportId}, o)).json();
                    exportCommentRevision = report.commentaires ? report.commentaires.revision : null;
                    return report;
                },
                download: async (confirmations, o) => telecharger(await exportRequete('/export.pptx', {revision: base, confirmations,
                    commentFormat: exportCommentFormat, commentRevision: exportCommentRevision, exportId: (o || {}).exportId}, o), 'presentation.pptx', o)
            }, suiviExport) : null,
        });
        if (!ws) return;
        wsRef = ws;
        wsCourant = ws;
        if (options.nouvelImport) history.replaceState(null, '', location.pathname);   // l'avis d'import ne revient pas au rechargement
        const panier = panierDeCreation(projet.projectId);
        if (panier) remplirDepuisPanier(ws, panier);
        ouvrirExportDemande();

        // métadonnées arrivées après l'ouverture : le panneau ouvert est redessiné
        pret.then(() => {
            const sel = ws.getSelection();
            if (sel.panel.open) ws.openPanel(sel.panel.tab);
        }, e => showToast(`Catalogue du DataLoader indisponible : ${e.message}`, 'error'));

        // -- intentions des modules --------------------------------------------------

        ecouter(EV.WORKSPACE_EXIT, true, () => { location.href = window.TRAME_BASE_URL + '/'; });

        ecouter(EV.WORKSPACE_SAVE_TEMPLATE, true, async detail => {
            const modele = await api('POST', '/modeles', {projet: ws.getProject(), nom: detail.templateName, auteur: Trame.auteur()});
            showToast(`Modèle « ${modele.name} » enregistré : il est proposé dans « Nouvelle présentation ».`);
        });

        let contexte = null, instance = null;

        function contexteValide(ctx) {
            const cible = ctx && U.findElement(ws.getProject(), ctx.elementId);
            if (!cible || cible.slide.slideId !== ctx.slideId) return null;
            const liaison = cible.element.bindings.find(b => b.bindingId === ctx.bindingId);
            if (!liaison || liaison.seriesId !== ctx.currentSeriesId || liaison.universeId !== ctx.currentUniverseId) return null;
            return {element: cible.element, liaison};
        }
        function memeContexte(a, b) {
            return !!a && !!b && ['projectId', 'slideId', 'elementId', 'bindingId', 'currentSeriesId', 'currentUniverseId'].every(k => a[k] === b[k]);
        }
        // Choix des données : le catalogue prend la place du contenu du panneau latéral du Workspace
        // (même colonne, sous le ruban, toute la hauteur) : jamais deux panneaux affichés à la fois.
        // « Retour aux données », Échap ou un autre élément sélectionné ramènent à l'onglet Données
        // sans modifier la liaison.
        const panneau = zone.querySelector('.dm-workspace-panel');
        const zoneChoix = document.createElement('div');
        zoneChoix.className = 'atelier-choix';
        zoneChoix.hidden = true;
        panneau.appendChild(zoneChoix);
        // TASK 08 : largeur du panneau réglable (souris, clavier), la même pour Données, Personnaliser et Choix
        redimensionnable(zone.querySelector('.dm-workspace-main'), panneau);
        // Le catalogue est maintenant dans le Workspace : ses touches (Suppr, flèches, Échap, Ctrl+Z…)
        // ne doivent pas agir sur la slide. Seul Ctrl+S (enregistrer) remonte.
        zoneChoix.addEventListener('keydown', e => {
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') return;
            if (e.key === 'Escape' && !e.defaultPrevented && contexte) { e.preventDefault(); fermerCatalogue(); }
            e.stopPropagation();
        });

        function ouvrirChoix() {
            if (!ws.getSelection().panel.open) ws.openPanel('data');
            panneau.classList.add('atelier-panneau--choix');
            zoneChoix.hidden = false;
        }
        function fermerCatalogue() {
            const ancienne = instance;
            instance = null; contexte = null;
            panneau.classList.remove('atelier-panneau--choix');
            zoneChoix.hidden = true;
            // le catalogue termine son rendu après avoir émis l'intention : il est détruit ensuite
            setTimeout(() => {
                if (ancienne) ancienne.destroy();
                if (!instance && !contexte) zoneChoix.textContent = '';
            }, 0);
        }

        ecouter(EV.BINDING_REPLACE_REQUEST, true, async ctx => {
            if (!contexteValide(ctx)) { showToast('Liaison introuvable : rechargez la présentation.', 'error'); return; }
            contexte = U.clone(ctx);
            if (instance) { instance.setContext(U.clone(ctx)); return; }   // déjà ouvert : nouvelle liaison ciblée
            ouvrirChoix();
            zoneChoix.innerHTML = '<div class="attente"><h2>Chargement du catalogue</h2><p>Jusqu\'à vingt secondes la première fois.</p><div class="barre indeterminee"><span></span></div></div>';
            let c;
            try { c = await chargerCatalogue(); }
            catch (e) { fermerCatalogue(); showToast(`Catalogue indisponible : ${e.message}`, 'error'); return; }
            if (!memeContexte(contexte, ctx)) return;
            zoneChoix.textContent = '';
            const racine = document.createElement('div');
            racine.className = 'atelier-choix-module dm-catalog-root--dock';
            zoneChoix.appendChild(racine);
            instance = DM.catalog.mount(racine, {universes: c.universes, series: c.series, context: U.clone(ctx),
                classification: c.classification, sync: c.sync, reload: () => chargerCatalogue(true), loadPoints: s => points(s.seriesId, 24), closeLabel: 'Retour aux données'});
        });

        ecouter(EV.CATALOG_CANCEL, true, () => fermerCatalogue());
        // un autre élément, une autre slide, l'onglet Personnaliser ou la fermeture du panneau : le choix est abandonné
        ecouter(EV.ELEMENT_SELECT, false, d => { if (contexte && d.elementId !== contexte.elementId) fermerCatalogue(); });
        ecouter(EV.SLIDE_SELECT, false, d => { if (contexte && d.slideId !== contexte.slideId) fermerCatalogue(); });
        ecouter(EV.PANEL_OPEN, false, d => { if (contexte && d.tab !== 'data') fermerCatalogue(); });
        ecouter(EV.PANEL_CLOSE, false, () => { if (contexte) fermerCatalogue(); });

        ecouter(EV.CATALOG_SERIES_CHOSEN, true, async detail => {
            if (!memeContexte(detail.context, contexte)) { showToast('Contexte de remplacement perdu : aucune liaison modifiée.', 'error'); return; }
            const ctx = contexte, cible = contexteValide(ctx), serie = seriesParId[detail.seriesId];
            if (!cible) { fermerCatalogue(); showToast('Liaison disparue entre-temps : aucune liaison modifiée.', 'error'); return; }
            if (!serie || serie.universeId !== detail.universeId) { showToast('Série inconnue : aucune liaison modifiée.', 'error'); return; }
            const resultat = await valeurs(cible.element, ctx.bindingId, serie);
            // Another object, source or panel may have been selected during this read.
            if (!memeContexte(contexte, ctx) || !contexteValide(ctx)) return;
            if (resultat.error) {
                fermerCatalogue();
                showToast(resultat.error, 'error');
                return;
            }
            const {changes, message, numericValue} = resultat;
            fermerCatalogue();
            ws.applyBindingReplacement({slideId: ctx.slideId, elementId: ctx.elementId, bindingId: ctx.bindingId,
                seriesId: serie.seriesId, universeId: serie.universeId, changes, message, numericValue});
        });
    }

    // « PowerPoint (.pptx) » de la fenêtre Exporter de l'accueil : la présentation s'ouvre sur son export (?exporter=1),
    // avec le contrôle préalable et les confirmations du Workspace ; un rechargement ne relance pas l'export.
    function ouvrirExportDemande() {
        if (!new URLSearchParams(location.search).has('exporter')) return;
        const url = new URL(location.href);
        url.searchParams.delete('exporter');
        history.replaceState(null, '', url);
        setTimeout(() => {
            const bouton = document.querySelector('[data-ref="btnExport"]');
            if (bouton && !bouton.hidden) bouton.click();
        }, 0);
    }

    // -- slides modèles ---------------------------------------------------------------------------------------
    // Panier de la bibliothèque de l'accueil (« Créer la présentation ») : la présentation vierge vient d'être créée,
    // ses slides arrivent ici par le chemin d'insertion du ruban (identifiants neufs, données relues, un seul pas).
    const CLE_PANIER = 'trame-panier-creation';
    function panierDeCreation(projectId) {
        if (!new URLSearchParams(location.search).has('panier')) return null;
        let d = null;
        try { d = JSON.parse(sessionStorage.getItem(CLE_PANIER)); sessionStorage.removeItem(CLE_PANIER); } catch (e) { d = null; }
        const url = new URL(location.href);
        url.searchParams.delete('panier');
        history.replaceState(null, '', url);   // un rechargement ne refait pas l'insertion
        return d && d.projectId === projectId && Array.isArray(d.elements) && d.elements.length ? d : null;
    }
    async function remplirDepuisPanier(ws, d) {
        const fermer = ws.toast(`Création de la présentation : ${d.elements.length} slide${d.elements.length > 1 ? 's' : ''} modèle${d.elements.length > 1 ? 's' : ''}…`,
            'info', {duration: 120000});   // fermé dès que l'insertion aboutit ou échoue
        try {
            if (!sourceModeles) throw new Error('bibliothèque indisponible sur cette page');
            const charge = await sourceModeles.instantiate({elements: d.elements, fonds: d.fonds || null, date: d.date || null});
            fermer();
            const r = await ws.insertTemplatePayload(charge, {remplacerVierge: true});
            if (!r || !r.ok) throw new Error((r && (r.message || (r.error && r.error.message))) || 'insertion refusée');
            await ws.save();
        } catch (e) {
            fermer();
            ws.toast(`Slides modèles non insérées : ${e.message || e}. Insertion › Slide modèle permet de réessayer.`, 'error', {duration: 12000});
        }
    }

    // Bibliothèque servie par /api/slides-modeles (slide-templates.js ; aucune authentification).
    // absente des pages qui ne chargent pas slide-templates.js (agent, données) : boutons désactivés avec leur raison
    const sourceModeles = DM.slideTemplates ? DM.slideTemplates.apiSource() : null;
    // Valeurs du DataLoader posées dans les slides instanciées AVANT leur insertion (même calcul que « Remplacer la
    // donnée ») : l'insertion reste un seul pas d'historique. Renvoie les messages des séries non relues.
    async function preparerSlidesModeles(slides) {
        const notes = [];
        const avecSeries = slides.some(s => s.elements.some(el => (el.bindings || []).some(b => b.seriesId)));
        if (avecSeries) {   // catalogue pas encore lu (volet Données jamais ouvert) : sinon toute série paraîtrait inconnue
            try { await chargerCatalogue(); }
            catch (e) { catalogue = null; return ['Catalogue du DataLoader indisponible : séries non relues']; }
        }
        for (const s of slides) {
            for (let i = 0; i < s.elements.length; i++) {
                let el = s.elements[i];
                for (const b of el.bindings || []) {
                    if (!b.seriesId) continue;
                    const serie = seriesParId[b.seriesId];
                    if (!serie) { notes.push(`${el.name || 'objet'} : série ${b.seriesId} inconnue du DataLoader`); continue; }
                    const r = await valeurs(el, b.bindingId, serie);
                    if (r.error) { notes.push(`${el.name || 'objet'} : ${r.error}`); continue; }
                    for (const ch of r.changes || []) {
                        const etape = U.applyElementChange(el, ch.path, ch.value);
                        if (etape.ok) el = etape.value;
                        else notes.push(`${el.name || 'objet'} : ${etape.error.message}`);
                    }
                }
                s.elements[i] = el;
            }
        }
        return notes;
    }

    // P10.5-02 : calcul EXTRAIT dans binding-values.js (partagé avec le moteur agent), même lecture des points.
    const valeurs = (element, bindingId, serie) => DM.bindingValues.valeurs(element, bindingId, serie, points, dateFr);

    // -- page Données : le catalogue en consultation ---------------------------------------

    async function consultation(options) {
        const zone = options.racine;
        let c;
        try { c = await chargerCatalogue(options.forcer); }
        catch (e) { zone.innerHTML = `<div class="carte empty-state">DataLoader indisponible : ${esc(e.message)}</div>`; return; }
        zone.textContent = '';
        const instance = DM.catalog.mount(zone, {universes: c.universes, series: c.series, context: null, chrome: 'none',
            classification: c.classification, sync: c.sync, reload: () => chargerCatalogue(true), loadPoints: s => points(s.seriesId, 24)});
        if (options.lu) options.lu(c);
        return instance;
    }
    ecouterConsultation();
    function ecouterConsultation() {
        if (!document.documentElement.hasAttribute('data-consultation')) return;
        ecouter(EV.CATALOG_SERIES_CHOSEN, true, detail => {
            const ids = detail.seriesIds || [detail.seriesId];
            const copie = navigator.clipboard && navigator.clipboard.writeText(ids.join('\n'));
            const conseil = 'Pour relier les séries : ouvrez une présentation et son panneau Données.';
            if (copie) return copie.then(() => showToast(ids.length + ' identifiant(s) copié(s). ' + conseil, 'info'),
                () => showToast('Copie indisponible. ' + conseil, 'error'));
            showToast(conseil, 'info');
        });
        ecouter(EV.CATALOG_CANCEL, true, () => {});
    }

    window.TrameAtelier = {workspace, consultation, chargerCatalogue, courant: () => wsCourant, modeles: sourceModeles};
})();
