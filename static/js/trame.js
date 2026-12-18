/* Trame : socle commun à toutes les pages (chargé par base.html, après ses utilitaires $, esc, api).
   - le nom de la personne : déclaratif, saisi librement, gardé dans ce navigateur (aucune connexion) ;
   - les favoris : propres à ce navigateur (alias, catégories, ordre), affichés dans la barre latérale. */
(function () {
    'use strict';
    const CLE_NOM = 'trame-nom', CLE_FAVORIS = 'trame-favoris', RAPIDES = 10;

    // localStorage peut être indisponible (navigation privée, stockage bloqué) : jamais bloquant.
    function lire(cle, defaut) {
        try { const brut = localStorage.getItem(cle); return brut === null ? defaut : JSON.parse(brut); } catch (e) { return defaut; }
    }
    function ecrire(cle, valeur) {
        try { localStorage.setItem(cle, JSON.stringify(valeur)); return true; } catch (e) { return false; }
    }

    // -- nom de la personne ---------------------------------------------------------------

    const auteur = () => lire(CLE_NOM, '') || '';

    function dessinerAuteur() {
        const nom = auteur(), lien = $('#qui');
        if (!lien) return;
        lien.querySelector('.nav-label').textContent = nom ? nom : 'Indiquer votre nom';
        lien.title = nom ? `Vous : ${nom} (cliquer pour changer)` : 'Indiquer votre nom';
    }

    // Nom confirmé : repère posé à chaque nom validé. Changer CAMPAGNE redemande le nom à tout le monde
    // (07/12/2026 : chacun confirme son nom à la connexion suivante, même s'il en avait déjà un).
    const CLE_CONFIRME = 'trame-nom-confirme', CAMPAGNE = '2026-12-07';
    const confirme = () => lire(CLE_CONFIRME, '') === CAMPAGNE;
    let obligatoireEnCours = null;   // promesse de la modale obligatoire, partagée avec les autres demandes

    // Promesse du nom : demandé une fois s'il manque (« Annuler » garde un nom vide, rien n'est bloqué).
    // obligatoire = à la connexion : ni « Annuler », ni croix, ni Échap ; un nom vide est refusé.
    function demanderAuteur(forcer, obligatoire) {
        if (auteur() && !forcer) return Promise.resolve(auteur());
        if (obligatoireEnCours && !obligatoire) return obligatoireEnCours;
        const promesse = new Promise(resolve => {
            const fond = document.createElement('div');
            fond.className = 'modal-overlay';
            const titre = obligatoire && auteur() ? 'Confirmez votre nom' : 'Votre nom';
            const intro = obligatoire
                ? `Il signera vos présentations, commentaires et demandes à l'assistant. Il reste dans ce navigateur.`
                : `Il apparaît dans l'historique des présentations (« créée par », « modifiée par »). Il reste dans ce navigateur.`;
            const fermeture = obligatoire ? '' : '<button class="modal-close" type="button" aria-label="Fermer">&times;</button>';
            const annuler = obligatoire ? '' : '<button class="btn btn-secondary" type="button" data-annuler>Annuler</button>';
            fond.innerHTML = `<div class="modal" role="dialog" aria-modal="true" aria-labelledby="qui-titre" style="width:min(440px,100%)">
                <div class="modal-header"><h2 id="qui-titre">${titre}</h2>${fermeture}</div>
                <form class="qui-form"><p class="intro" style="margin:0 0 12px">${intro}</p>
                <input class="champ-nom" name="nom" maxlength="80" autocomplete="name" placeholder="Prénom Nom" value="${esc(auteur())}" aria-label="Votre nom">
                <p class="qui-erreur" role="alert" hidden style="margin:6px 0 0;color:var(--danger);font-size:12.5px">Indiquez votre nom pour continuer.</p></form>
                <div class="modal-footer"><span class="modal-footer-spacer"></span>${annuler}
                <button class="btn btn-primary" type="button" data-valider>Enregistrer</button></div></div>`;
            document.body.appendChild(fond);
            const champ = fond.querySelector('input'), erreur = fond.querySelector('.qui-erreur');
            const fermer = valider => {
                if (valider) {
                    const nom = champ.value.trim().replace(/\s+/g, ' ').slice(0, 80);
                    if (obligatoire && !nom) { erreur.hidden = false; champ.focus(); return; }
                    const avant = auteur();
                    ecrire(CLE_NOM, nom); if (nom) ecrire(CLE_CONFIRME, CAMPAGNE); dessinerAuteur();
                    // P7-12 (SEC-06) : un autre nom vide le cache local ; ce n'est pas une authentification.
                    if (auteur() !== avant) document.dispatchEvent(new CustomEvent('trame:auteur', {detail: {auteur: auteur()}}));
                } else if (obligatoire) return;
                fermerEnDouceur(fond, true); resolve(auteur());
            };
            champ.addEventListener('input', () => { erreur.hidden = true; });
            fond.querySelector('[data-valider]').addEventListener('click', () => fermer(true));
            if (!obligatoire) {
                fond.querySelector('[data-annuler]').addEventListener('click', () => fermer(false));
                fond.querySelector('.modal-close').addEventListener('click', () => fermer(false));
            }
            fond.querySelector('form').addEventListener('submit', e => { e.preventDefault(); fermer(true); });
            fond.addEventListener('keydown', e => { if (e.key === 'Escape') { e.preventDefault(); fermer(false); } });
            fond.addEventListener('click', e => { if (e.target === fond) fermer(false); });
            champ.focus(); champ.select();
        });
        if (obligatoire) obligatoireEnCours = promesse.finally(() => { obligatoireEnCours = null; });
        return promesse;
    }

    // -- favoris ----------------------------------------------------------------------------

    function etat() {
        const e = lire(CLE_FAVORIS, null);
        return e && Array.isArray(e.favoris) && Array.isArray(e.categories) ? e : {favoris: [], categories: []};
    }
    function poser(e) {
        const ok = ecrire(CLE_FAVORIS, e);
        if (!ok) showToast('Favoris non enregistrés : stockage du navigateur indisponible.', 'error');
        dessinerFavoris();
        document.dispatchEvent(new CustomEvent('trame:favoris'));
        return ok;
    }
    const nettoyerLibelle = libelle => String(libelle || '').trim().replace(/\s+/g, ' ').slice(0, 60);
    const favoris = {
        lister: () => etat().favoris,
        categories: () => etat().categories,
        est: id => etat().favoris.some(f => f.projectId === id),
        basculer(projet) {
            const e = etat(), i = e.favoris.findIndex(f => f.projectId === projet.projectId);
            if (i === -1) e.favoris.push({projectId: projet.projectId, nom: projet.name, alias: '', categorie: ''});
            else e.favoris.splice(i, 1);
            poser(e);
            return i === -1;
        },
        retirer(id) { const e = etat(); e.favoris = e.favoris.filter(f => f.projectId !== id); poser(e); },
        modifier(id, champs) {
            const e = etat(), f = e.favoris.find(x => x.projectId === id);
            if (f) { Object.assign(f, champs); poser(e); }
        },
        deplacer(id, sens) {
            const e = etat(), i = e.favoris.findIndex(f => f.projectId === id), j = i + sens;
            if (i === -1 || j < 0 || j >= e.favoris.length) return;
            [e.favoris[i], e.favoris[j]] = [e.favoris[j], e.favoris[i]];
            poser(e);
        },
        // Motif du refus d'un libellé (vide, ou déjà pris sans tenir compte de la casse), sinon '' (TASK 23)
        verifierLibelle(libelle, idExclu) {
            const propre = nettoyerLibelle(libelle);
            if (!propre) return 'Indiquez un nom de catégorie.';
            const double = etat().categories.find(c => c.id !== idExclu && c.libelle.toLocaleLowerCase('fr') === propre.toLocaleLowerCase('fr'));
            return double ? `La catégorie « ${double.libelle} » existe déjà.` : '';
        },
        // La catégorie créée, ou null : libellé refusé (verifierLibelle) ou stockage du navigateur indisponible.
        ajouterCategorie(libelle) {
            if (favoris.verifierLibelle(libelle)) return null;
            const e = etat();
            const categorie = {id: 'cat-' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5), libelle: nettoyerLibelle(libelle)};
            e.categories.push(categorie);
            return poser(e) ? categorie : null;
        },
        renommerCategorie(id, libelle) {
            const e = etat(), c = e.categories.find(x => x.id === id);
            if (c && !favoris.verifierLibelle(libelle, id)) { c.libelle = nettoyerLibelle(libelle); poser(e); }
        },
        supprimerCategorie(id) {
            const e = etat();
            e.categories = e.categories.filter(c => c.id !== id);
            e.favoris.forEach(f => { if (f.categorie === id) f.categorie = ''; });
            poser(e);
        },
        // Noms à jour depuis la liste des projets. P9-11 D2 : AUCUN favori n'est jamais supprimé par cette synchronisation
        // (seule une action volontaire le retire) : un projet absent des présentations actives — à la corbeille, ou absent
        // des deux lectures (restauration entre les deux, réponse partielle) — garde alias, catégorie et place, marqué
        // « corbeille » (masqué de la barre) ; il réapparaît dès qu'il est de nouveau actif. Réponse invalide : rien touché.
        synchroniser(projets, corbeille) {
            if (!Array.isArray(projets)) return;
            const e = etat(), parId = new Map(projets.map(p => [p.projectId, p])), jetes = new Map((Array.isArray(corbeille) ? corbeille : []).map(p => [p.projectId, p]));
            const avant = JSON.stringify(e.favoris);
            e.favoris.forEach(f => {
                const p = parId.get(f.projectId) || jetes.get(f.projectId);
                if (p && p.name) f.nom = p.name;
                if (parId.has(f.projectId)) delete f.corbeille; else f.corbeille = true;
            });
            if (JSON.stringify(e.favoris) !== avant) poser(e);
        },
        libelle: f => f.alias || f.nom || 'Présentation',
    };

    function dessinerFavoris() {
        const liste = $('#favoris-rapides');
        if (!liste) return;
        const tous = favoris.lister().filter(f => !f.corbeille), cats = favoris.categories();   // P9-11 : corbeille masquée
        const actif = (location.pathname.match(/\/projets\/([^/]+)$/) || [])[1];
        const lien = f => `<a href="${window.TRAME_BASE_URL}/projets/${encodeURIComponent(f.projectId)}"
            class="nav-item ${f.projectId === actif ? 'active' : ''}" title="${esc(favoris.libelle(f))}">
            <svg class="nav-icon" viewBox="0 0 24 24"><path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/></svg>
            <span class="nav-label">${esc(favoris.libelle(f))}</span></a>`;
        let html;
        if (!cats.length) html = tous.slice(0, RAPIDES).map(lien).join('');
        else {
            // TASK 23 : chaque catégorie s'affiche dès sa création, même vide, avec ses favoris rangés dessous ; les
            // RAPIDES premiers favoris (dans cet ordre) restent dans la barre, les autres sous « … autre(s) favori(s) »
            const connues = new Set(cats.map(c => c.id));
            const groupes = cats.map(c => ({libelle: c.libelle, favoris: tous.filter(f => f.categorie === c.id)}));
            const sans = tous.filter(f => !connues.has(f.categorie));
            if (sans.length) groupes.push({libelle: 'Sans catégorie', favoris: sans});
            let reste = RAPIDES;
            html = groupes.map(g => {
                const montres = g.favoris.slice(0, reste);
                reste -= montres.length;
                return `<div class="favoris-categorie nav-label" title="${esc(g.libelle)} : ${g.favoris.length} favori(s)">
                    <span class="favoris-categorie-nom">${esc(g.libelle)}</span><span class="favoris-compteur">${g.favoris.length}</span></div>`
                    + montres.map(lien).join('');
            }).join('');
        }
        liste.innerHTML = html || '<div class="favoris-vide nav-label">Aucun favori : l\'étoile d\'une présentation l\'ajoute ici.</div>';
        const plus = $('#favoris-plus');
        if (plus) { plus.hidden = tous.length <= RAPIDES; plus.querySelector('.nav-label').textContent = `${tous.length - RAPIDES} autre(s) favori(s)…`; }
    }

    // Gestion des favoris : renommer (alias), classer, ordonner, retirer ; catégories.
    function gererFavoris() {
        const fond = document.createElement('div');
        fond.className = 'modal-overlay';
        fond.innerHTML = `<div class="modal favoris-modale" role="dialog" aria-modal="true" aria-labelledby="fav-titre">
            <div class="modal-header"><h2 id="fav-titre">Gérer mes favoris</h2><button class="modal-close" type="button" aria-label="Fermer">&times;</button></div>
            <div class="favoris-corps"></div>
            <p class="favoris-statut" role="status" aria-live="polite"></p>
            <div class="modal-footer"><span class="muet" style="font-size:12px">Chaque modification est enregistrée aussitôt, dans ce navigateur.
            Les ${RAPIDES} premiers favoris figurent dans la barre latérale, rangés par catégorie.</span>
            <span class="modal-footer-spacer"></span><button class="btn btn-primary" type="button" data-fermer>Fermer</button></div></div>`;
        document.body.appendChild(fond);
        const corps = fond.querySelector('.favoris-corps'), statut = fond.querySelector('.favoris-statut');
        const annoncer = (texte, erreur) => { statut.textContent = texte; statut.classList.toggle('favoris-statut-erreur', !!erreur); };
        const compte = id => favoris.lister().filter(f => f.categorie === id).length;
        function dessiner() {
            const cats = favoris.categories(), liste = favoris.lister();
            const options = sel => `<option value="">Sans catégorie</option>` + cats.map(c => `<option value="${esc(c.id)}" ${c.id === sel ? 'selected' : ''}>${esc(c.libelle)}</option>`).join('');
            corps.innerHTML = `<div class="table-scroll"><table class="data-table"><thead><tr><th>#</th><th>Présentation</th><th>Nom affiché</th><th>Catégorie</th><th></th></tr></thead><tbody>
                ${liste.map((f, i) => `<tr data-id="${esc(f.projectId)}"><td class="numeric muet">${i + 1}</td><td>${esc(f.nom)}</td>
                    <td><input class="champ" data-alias value="${esc(f.alias)}" placeholder="${esc(f.nom)}" maxlength="80" aria-label="Nom affiché de ${esc(f.nom)}"></td>
                    <td><select class="champ" data-categorie aria-label="Catégorie de ${esc(f.nom)}">${options(f.categorie)}</select></td>
                    <td class="actions"><button class="btn btn-ghost btn-sm" data-monter ${i ? '' : 'disabled'} aria-label="Monter">↑</button>
                    <button class="btn btn-ghost btn-sm" data-descendre ${i < liste.length - 1 ? '' : 'disabled'} aria-label="Descendre">↓</button>
                    <button class="btn btn-ghost btn-sm" data-retirer>Retirer</button></td></tr>`).join('')
                || '<tr><td colspan="5" class="empty-state">Aucun favori pour l\'instant.</td></tr>'}</tbody></table></div>
                <h3 class="favoris-sous-titre">Catégories</h3>
                <div class="rangee">${cats.map(c => `<span class="categorie" data-cat="${esc(c.id)}"><input class="champ" data-libelle value="${esc(c.libelle)}" maxlength="60" aria-label="Catégorie">
                    <span class="favoris-compteur" title="Favoris dans cette catégorie">${compte(c.id)}</span>
                    <button class="btn btn-ghost btn-sm" data-supprimer-cat aria-label="Supprimer la catégorie ${esc(c.libelle)}">&times;</button></span>`).join('')}
                    <form class="rangee" data-nouvelle-cat><input class="champ" name="libelle" maxlength="60" placeholder="Nouvelle catégorie" aria-label="Nouvelle catégorie">
                    <button class="btn btn-secondary btn-sm" type="submit">Ajouter</button></form></div>`;
        }
        // Une saisie met la fenêtre à jour sur place, sans la redessiner : le « change » part quand le champ perd
        // le focus, donc pendant le clic sur un bouton ; reconstruire ce bouton annulait le clic (« Ajouter », ×, ↓…).
        corps.addEventListener('change', e => {
            const ligne = e.target.closest('tr[data-id]'), cat = e.target.closest('[data-cat]');
            if (ligne && e.target.matches('[data-alias]')) {
                e.target.value = e.target.value.trim().slice(0, 80);
                favoris.modifier(ligne.dataset.id, {alias: e.target.value});
            } else if (ligne && e.target.matches('[data-categorie]')) {
                favoris.modifier(ligne.dataset.id, {categorie: e.target.value});
                corps.querySelectorAll('[data-cat]').forEach(c => { c.querySelector('.favoris-compteur').textContent = compte(c.dataset.cat); });
            } else if (cat && e.target.matches('[data-libelle]')) {
                const refus = favoris.verifierLibelle(e.target.value, cat.dataset.cat);
                if (refus) annoncer(`${refus} Nom précédent conservé.`, true);
                else favoris.renommerCategorie(cat.dataset.cat, e.target.value);
                const libelle = (favoris.categories().find(c => c.id === cat.dataset.cat) || {}).libelle || '';
                e.target.value = libelle;   // libellé vide ou en double refusé : celui d'avant revient
                corps.querySelectorAll(`option[value="${CSS.escape(cat.dataset.cat)}"]`).forEach(o => { o.textContent = libelle; });
                cat.querySelector('[data-supprimer-cat]').setAttribute('aria-label', `Supprimer la catégorie ${libelle}`);
            }
        });
        corps.addEventListener('click', e => {
            const ligne = e.target.closest('tr[data-id]'), cat = e.target.closest('[data-cat]');
            if (ligne && e.target.closest('[data-monter]')) favoris.deplacer(ligne.dataset.id, -1);
            else if (ligne && e.target.closest('[data-descendre]')) favoris.deplacer(ligne.dataset.id, 1);
            else if (ligne && e.target.closest('[data-retirer]')) favoris.retirer(ligne.dataset.id);
            else if (cat && e.target.closest('[data-supprimer-cat]')) {
                const libelle = (favoris.categories().find(c => c.id === cat.dataset.cat) || {}).libelle || '';
                favoris.supprimerCategorie(cat.dataset.cat);
                annoncer(`Catégorie « ${libelle} » supprimée ; ses favoris passent en « Sans catégorie ».`);
            } else return;
            dessiner();
        });
        // « Ajouter », Entrée ou fermeture avec un nom saisi : la catégorie est créée et annoncée, sinon le motif s'affiche
        function ajouter(libelle) {
            const refus = favoris.verifierLibelle(libelle);
            if (refus) { annoncer(refus, true); return false; }
            const categorie = favoris.ajouterCategorie(libelle);
            if (!categorie) { annoncer('Catégorie non enregistrée : stockage du navigateur indisponible.', true); return false; }
            dessiner();
            annoncer(`Catégorie « ${categorie.libelle} » ajoutée.`);
            return true;
        }
        corps.addEventListener('submit', e => {
            e.preventDefault();
            ajouter(e.target.elements.libelle.value);
            corps.querySelector('[data-nouvelle-cat] [name=libelle]').focus();   // catégories suivantes au clavier
        });
        // Fermer, Échap ou clic extérieur : la saisie en cours d'un nom affiché ou d'un renommage est validée, comme
        // toute modification ; seuls « Ajouter » et Entrée créent une catégorie. Un nom tapé sans eux n'est pas créé,
        // et la notification le dit (choix, 23/10).
        function fermer() {
            const actif = document.activeElement;
            if (actif && fond.contains(actif) && actif.matches('input')) actif.blur();   // « change » : enregistrement
            const saisi = nettoyerLibelle(corps.querySelector('[data-nouvelle-cat] [name=libelle]').value);
            if (saisi) showToast(`Catégorie « ${saisi} » non créée : utilisez « Ajouter » ou Entrée.`, 'info');
            fermerEnDouceur(fond, true);
        }
        fond.querySelector('[data-fermer]').addEventListener('click', fermer);
        fond.querySelector('.modal-close').addEventListener('click', fermer);
        fond.addEventListener('click', e => { if (e.target === fond) fermer(); });
        fond.addEventListener('keydown', e => { if (e.key === 'Escape') fermer(); });
        dessiner();
        fond.querySelector('[data-fermer]').focus();
    }

    window.Trame = {auteur, demanderAuteur, favoris, gererFavoris};

    // À la connexion : nom absent ou pas encore confirmé pour CAMPAGNE → modale obligatoire (nom prérempli s'il existe).
    // Rien pour un navigateur piloté (tests, Chrome de l'assistant) ni quand le stockage est bloqué (on ne
    // pourrait pas retenir la réponse : la modale bloquerait chaque page).
    function exigerNom() {
        if ((auteur() && confirme()) || navigator.webdriver) return;
        try { localStorage.setItem('trame-test', '1'); localStorage.removeItem('trame-test'); } catch (e) { return; }
        if (document.querySelector('.modal-overlay:not([hidden])')) return;   // une autre modale est déjà ouverte
        demanderAuteur(true, true);
    }

    document.addEventListener('DOMContentLoaded', () => {
        dessinerAuteur();
        dessinerFavoris();
        exigerNom();
        const qui = $('#qui');
        if (qui) qui.addEventListener('click', e => { e.preventDefault(); demanderAuteur(true); });
        const gerer = $('#favoris-gerer'), plus = $('#favoris-plus');
        if (gerer) gerer.addEventListener('click', gererFavoris);
        if (plus) plus.addEventListener('click', e => { e.preventDefault(); gererFavoris(); });
    });
    window.addEventListener('storage', e => { if (e.key === CLE_FAVORIS) dessinerFavoris(); if (e.key === CLE_NOM) dessinerAuteur(); });
})();
