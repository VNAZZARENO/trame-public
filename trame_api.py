"""Point d'entrée du service Trame (port 7023 par défaut) : pages, API et fichiers statiques.

Aucune authentification : outil interne, servi derrière le portail sous /Trame. Le nom de la
personne (« auteur ») est déclaratif, saisi dans le navigateur.
"""
from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from urllib.parse import quote

import httpx
import uvicorn
from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from config import BASE_DIR, Settings
from trame import query_source
from trame import commentaires, donnees, excel_source, export_pdf, export_plan, export_pptx, export_service, export_suivi, fichiers, magasin, projets, themes

PAGES = {"accueil": "Accueil", "workspace": "Workspace", "donnees": "Données", "configuration": "Configuration",
         "presentation": "Présentation"}
FORMATS_A4 = {"a4-paysage": (841.875, 595.25), "a4-portrait": (595.25, 841.875)}   # points
# version des fichiers statiques, à monter quand ils changent (le navigateur les garde en cache)
VERSION_STATIQUE = "310"


def creer_app(reglages: Settings | None = None) -> FastAPI:
    reglages = reglages or Settings()
    app = FastAPI(title="Trame", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(GZipMiddleware, minimum_size=2048)   # le catalogue des séries pèse quelques Mo
    app.state.reglages = reglages
    # remplaçable dans les tests : le rendu LibreOffice y est simulé, sans fil d'exécution
    app.state.lancer = lambda depot_id: threading.Thread(
        target=magasin.traiter_depot, args=(reglages, depot_id), daemon=True).start()
    gabarits = Jinja2Templates(directory=BASE_DIR / "templates")

    @app.exception_handler(projets.ProjetInvalide)
    async def projet_invalide(request: Request, exc: projets.ProjetInvalide):
        # fichier illisible ou refusé par la validation (lecture, copie, modèle) : 422 avec le message, pas une 500
        return JSONResponse(status_code=422, content={"detail": str(exc) or "Projet invalide."})

    @app.exception_handler(fichiers.FichierOccupe)
    async def fichier_occupe(request: Request, exc: fichiers.FichierOccupe):
        # TASK 18 : fichier tenu par un autre programme malgré les nouveaux essais ; le message dit ce qui a (ou n'a
        # pas) été fait, posé par la fonction concernée (projets, magasin)
        return JSONResponse(status_code=503, headers={"Retry-After": "2"}, content={"detail": exc.strerror or str(exc)})

    def prefixe(request: Request) -> str:
        return (request.headers.get("x-proxy-prefix") or reglages.base_url).rstrip("/")

    def page(request: Request, nom: str, **contexte):
        return gabarits.TemplateResponse(request, f"{nom}.html", {
            "base_url": prefixe(request), "page": nom, "titre": PAGES.get(nom, "Trame"), "v": VERSION_STATIQUE,
            "calculation_capabilities": dict(contract="trame-calc-1", **({"formulaSources": "trame-source-1"} if reglages.phase6_formula_sources else {})) if reglages.phase6_calculations else {},
            **contexte})

    async def corps_json(request: Request, limite: int) -> dict:
        brut = await request.body()
        if len(brut) > limite:
            raise HTTPException(413, f"Présentation trop lourde (plus de {limite // 1024 // 1024} Mo, images comprises).")
        try:
            corps = json.loads(brut or b"{}")
        except ValueError as exc:
            raise HTTPException(400, "Corps JSON illisible.") from exc
        if not isinstance(corps, dict):
            raise HTTPException(422, "Objet JSON attendu.")
        return corps

    def projet_ou_404(projet_id: str) -> dict:
        projet = projets.lire(reglages, projet_id)
        if projet is None:
            raise HTTPException(404, "Présentation inconnue.")
        return projet

    @app.get("/api/health")
    def sante():
        return {"status": "ok", "service": "trame"}

    # -- présentations déposées (import d'un .pptx) ----------------------------------

    @app.get("/api/depots")
    def depots():
        return magasin.lister_depots(reglages)

    @app.post("/api/depots")
    async def deposer(fichier: UploadFile = File(...), auteur: str = Form("")):
        nom = Path(fichier.filename or "presentation.pptx").name
        if not nom.lower().endswith(".pptx"):
            raise HTTPException(400, "Seuls les fichiers .pptx sont acceptés.")
        contenu = await fichier.read(reglages.taille_max + 1)
        if len(contenu) > reglages.taille_max:
            raise HTTPException(413, f"Fichier trop lourd (plus de {reglages.taille_max // 1024 // 1024} Mo).")
        if not contenu.startswith(b"PK"):
            raise HTTPException(400, "Ce fichier n'est pas un .pptx valide.")
        manifeste = magasin.creer_depot(reglages, nom, contenu, " ".join(auteur.split())[:80])
        app.state.lancer(manifeste["id"])
        return manifeste

    @app.get("/api/depots/{depot_id}")
    def depot(depot_id: str):
        manifeste = magasin.lire_depot(reglages, depot_id)
        if manifeste is None:
            raise HTTPException(404, "Présentation inconnue.")
        return manifeste

    @app.delete("/api/depots/{depot_id}")
    def supprimer_depot(depot_id: str):
        if not magasin.supprimer_depot(reglages, depot_id):
            raise HTTPException(404, "Présentation inconnue.")
        return {"supprime": depot_id}

    @app.get("/api/depots/{depot_id}/diapositives/{rang}.png")
    def image_diapositive(depot_id: str, rang: int):
        dossier = magasin.dossier_depot(reglages, depot_id)
        chemin = None if dossier is None else dossier / "diapositives" / f"{rang:03d}.png"
        if chemin is None or not chemin.exists():
            raise HTTPException(404, "Image inconnue.")
        return FileResponse(chemin, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/api/depots/{depot_id}/fichier")
    def fichier_source(depot_id: str):
        dossier, manifeste = magasin.dossier_depot(reglages, depot_id), magasin.lire_depot(reglages, depot_id)
        if dossier is None:
            raise HTTPException(404, "Présentation inconnue.")
        return FileResponse(dossier / "source.pptx", filename=manifeste["fichier"])

    from trame import synthetic_benchmarks

    @app.get("/api/series-synthetiques")
    def lire_series_synthetiques():
        return synthetic_benchmarks.lire(reglages)

    @app.put("/api/series-synthetiques")
    async def enregistrer_serie_synthetique(request: Request):
        body = await corps_json(request, 8 * 1024)
        try:
            return synthetic_benchmarks.enregistrer(reglages, body.get("model"), body.get("base"))
        except projets.Conflit as exc:
            raise HTTPException(409, str(exc)) from exc

    # Catalogue partagé : préférence d'affichage et modèles, sans toucher aux projets.
    @app.get("/api/themes")
    def lire_themes():
        return themes.lire(reglages)

    @app.put("/api/themes")
    async def enregistrer_themes(request: Request):
        body = await corps_json(request, 128 * 1024)
        try:
            return themes.enregistrer(reglages, body.get("catalog"), body.get("base"))
        except projets.Conflit as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/api/themes/pipette")
    async def ajouter_couleur_pipette(request: Request):
        body = await corps_json(request, 8 * 1024)
        return themes.ajouter_pipette(reglages, body.get("color"))

    @app.put("/api/themes/palettes-couleurs")
    async def enregistrer_palettes_couleurs(request: Request):
        body = await corps_json(request, 64 * 1024)
        try:
            return themes.enregistrer_palettes_couleurs(reglages, body.get("base"), body.get("pipette"), body.get("customPalettes"))
        except projets.Conflit as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.delete("/api/themes/pipette/{hex_code}")
    def supprimer_couleur_pipette(hex_code: str):
        return themes.supprimer_pipette(reglages, hex_code)

    # -- P9-12 : automatisation Excel (lecture seule des classeurs des emplacements autorisés) ----------------------

    @app.exception_handler(excel_source.ErreurExcel)
    async def erreur_excel(request: Request, exc: excel_source.ErreurExcel):
        return JSONResponse(status_code=exc.statut, content={"detail": str(exc)})

    @app.get("/api/excel/fichiers")
    def excel_fichiers():
        return excel_source.lister(reglages)

    @app.post("/api/excel/inspecter")
    async def excel_inspecter(request: Request):
        body = await corps_json(request, 16 * 1024)
        return await run_in_threadpool(excel_source.inspecter, reglages, body.get("source"))

    @app.post("/api/excel/lire")
    async def excel_lire(request: Request):
        body = await corps_json(request, 64 * 1024)
        return await run_in_threadpool(excel_source.lire, reglages, body.get("source"), body.get("objets"))

    # -- 09/12/2026 : objets Query (tableaux importés d'une requête Query ; Query lu de serveur à serveur) ---------------

    @app.exception_handler(query_source.QueryRefus)
    async def erreur_query_refus(request: Request, exc: query_source.QueryRefus):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(query_source.QueryIndisponible)
    async def erreur_query_indisponible(request: Request, exc: query_source.QueryIndisponible):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.exception_handler(query_source.QueryVerrouille)
    async def erreur_query_verrouille(request: Request, exc: query_source.QueryVerrouille):
        return JSONResponse(status_code=401, content={"detail": str(exc), "code": exc.code})

    def acces_query(request: Request):
        """Adresse de Query et jeton MANDATES de la personne, pour cette demande seulement."""
        return query_source.liaison(reglages, request.headers.get("x-mandates-token"))

    @app.get("/api/query/banque")
    def query_banque(request: Request):
        return query_source.banque(acces_query(request))

    @app.get("/api/query/requetes/{requete_id}")
    def query_requete(requete_id: str, request: Request):
        return query_source.requete(acces_query(request), requete_id)

    @app.post("/api/query/apercu")
    async def query_apercu(request: Request):
        b = await corps_json(request, 64 * 1024)
        return await run_in_threadpool(query_source.apercu, acces_query(request), str(b.get("requeteId") or ""), b.get("params"),
                                       b.get("contexte") or {}, bool(b.get("forcer")))

    @app.post("/api/query/tableau")
    async def query_tableau(request: Request):
        b = await corps_json(request, 64 * 1024)
        return await run_in_threadpool(query_source.nouveau_tableau, acces_query(request), b)

    @app.post("/api/query/actualiser")
    async def query_actualiser(request: Request):
        b = await corps_json(request, 2 * 1024 * 1024)
        return await run_in_threadpool(query_source.actualiser, acces_query(request), b.get("element"), b.get("contexte") or {},
                                       bool(b.get("reprendre")), bool(b.get("forcer")))

    @app.post("/api/query/versions")
    async def query_versions(request: Request):
        b = await corps_json(request, 64 * 1024)
        return await run_in_threadpool(query_source.etat_versions, acces_query(request), b.get("ids") or [], b.get("graphiques"))

    # 10/12/2026, lot 2 : graphiques Visualize de Query convertis en graphiques Trame natifs
    @app.get("/api/query/graphiques")
    def query_graphiques(request: Request):
        return query_source.banque(acces_query(request), "graphiques")

    @app.post("/api/query/graphique/apercu")
    async def query_graphique_apercu(request: Request):
        b = await corps_json(request, 64 * 1024)
        return await run_in_threadpool(query_source.apercu_graphique, acces_query(request), str(b.get("graphiqueId") or ""), b.get("params"),
                                       b.get("contexte") or {}, bool(b.get("forcer")))

    @app.post("/api/query/graphique")
    async def query_graphique(request: Request):
        b = await corps_json(request, 64 * 1024)
        return await run_in_threadpool(query_source.nouveau_graphique, acces_query(request), b)

    # -- projets de l'atelier --------------------------------------------------------

    @app.get('/api/projets/{projet_id}/commentaires')
    def lire_commentaires(projet_id: str):
        projet_ou_404(projet_id)
        return commentaires.lire(reglages, projet_id)

    @app.put('/api/projets/{projet_id}/commentaires')
    async def modifier_commentaires(projet_id: str, request: Request):
        projet_ou_404(projet_id)
        body = await corps_json(request, 256 * 1024)
        try:
            return commentaires.modifier(reglages, projet_id, body)
        except projets.Conflit as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.get("/api/projets")
    def lister_projets():
        return projets.lister(reglages)

    @app.post("/api/projets")
    def creer_projet(corps: dict = Body(...)):
        auteur = corps.get("auteur")
        if corps.get("modele_id"):
            projet = projets.depuis_modele(reglages, str(corps["modele_id"]), auteur)
            if projet is None:
                raise HTTPException(404, "Modèle inconnu.")
        else:
            neuf = projets.vierge(corps.get("nom"))
            fmt = corps.get("format")
            if fmt is not None:   # présentation A4 ; sans format : 16:9
                if fmt not in FORMATS_A4:
                    raise HTTPException(422, "format : a4-paysage ou a4-portrait attendu.")
                w, h = FORMATS_A4[fmt]
                neuf["slideSize"] = {"aspectRatio": "A4", "widthPt": w, "heightPt": h}
            projet = projets.creer(reglages, neuf, auteur)
        return projets.resume(projet)

    @app.get("/api/projets/{projet_id}")
    def lire_projet(projet_id: str):
        return projet_ou_404(projet_id)

    # -- P10-02 : suivi et annulation des exports (exportId tiré par le navigateur, registre en mémoire) -------------
    def suivi_ouvert(export_id, projet_id: str, fmt: str) -> export_suivi.Suivi:
        try:
            return export_suivi.ouvrir(export_id, projet_id, fmt)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except export_suivi.ExportDejaEnCours as exc:
            raise HTTPException(exc.statut, str(exc)) from exc

    def dans_fil(suivi: export_suivi.Suivi, fn, *args):
        """Exécuté dans le fil de travail : le suivi n'est retiré qu'à la fin RÉELLE du traitement."""
        try:
            with export_suivi.actif(suivi):   # les moteurs lisent ce suivi sans changer de signature
                res = fn(*args)
                suivi.verifier()   # annulation arrivée pendant une phase finale non interruptible : jamais une réussite
                return res
        finally:
            export_suivi.fermer(suivi)

    async def executer_suivi(request: Request, suivi: export_suivi.Suivi, fn, *args):
        """Traitement d'export hors de la boucle d'événements ; navigateur déconnecté (F5, fermeture, coupure réseau)
        ou requête interrompue = annulation demandée au moteur. Annulé → 409 + X-Trame-Export: annule, aucun fichier."""
        tache = asyncio.ensure_future(run_in_threadpool(dans_fil, suivi, fn, *args))
        try:
            while not tache.done():
                await asyncio.wait({tache}, timeout=0.25)
                if not tache.done() and not suivi.annule and await request.is_disconnected():
                    suivi.annuler()
        except asyncio.CancelledError:
            suivi.annuler()
            raise
        try:
            return tache.result()
        except export_suivi.ExportAnnule as exc:
            raise HTTPException(409, "Export annulé : aucun fichier produit.", headers={"X-Trame-Export": "annule"}) from exc

    @app.get("/api/projets/{projet_id}/exports/{export_id}")
    def export_etat(projet_id: str, export_id: str):
        etat = export_suivi.lire(projet_id, export_id) if projets.ID_PROJET.fullmatch(projet_id or "") else None
        if etat is None:
            raise HTTPException(404, "Aucun export en cours avec cet identifiant.")
        return etat

    @app.post("/api/projets/{projet_id}/exports/{export_id}/annuler")
    def export_annuler(projet_id: str, export_id: str):
        """Demande d'arrêt idempotente ; l'arrêt RÉEL est constaté quand l'état devient 404. Export PDF connu de cette
        présentation (en cours ou terminé depuis peu, ex. refus dans la fenêtre de contrôle) : ses PDF sont retirés du
        cache (export abandonné). Identifiant inconnu : aucun effet, le cache n'est pas touché."""
        if not projets.ID_PROJET.fullmatch(projet_id or "") or not export_suivi.ID_EXPORT.fullmatch(export_id or ""):
            raise HTTPException(404, "Export inconnu.")
        actif = export_suivi.annuler(projet_id, export_id)
        if export_suivi.format_connu(projet_id, export_id) == "pdf":   # après annuler : un export fini entre-temps reste connu
            export_pdf.oublier(projet_id)
        return {"exportId": export_id, "etat": "arret-demande" if actif else "aucun-traitement"}

    # -- export PDF (P6-PDF) : désactivé par défaut (TRAME_EXPORT_PDF) ---------------
    async def export_pdf_demande(projet_id: str, request: Request) -> tuple[dict, bool, object]:
        if not reglages.export_pdf:
            raise HTTPException(503, "Export PDF en attente de validation.")
        if not projets.ID_PROJET.fullmatch(projet_id or ""):
            raise HTTPException(404, "Présentation inconnue.")
        corps = await corps_json(request, 64 * 1024)
        revision = corps.get("revision")
        if type(revision) is not int or revision < 0:
            raise HTTPException(422, "revision : révision entière enregistrée attendue.")
        masquees = corps.get("masquees", "exclure")
        if masquees not in ("inclure", "exclure"):
            raise HTTPException(422, "masquees : « inclure » ou « exclure » attendu.")
        projet = projet_ou_404(projet_id)
        if (projet.get("trame") or {}).get("revision", 0) != revision:
            raise HTTPException(409, "Enregistrez la présentation avant d'exporter : la version enregistrée a changé.")
        return projet, masquees == "inclure", corps.get("exportId")

    def export_pdf_executer(projet: dict, inclure: bool):
        try:
            return export_pdf.generer(reglages, projet, inclure)
        except export_pdf.ExportPdfImpossible as exc:
            raise HTTPException(exc.statut, str(exc)) from exc

    @app.post("/api/projets/{projet_id}/export-pdf/controle")
    async def export_pdf_controle(projet_id: str, request: Request):
        projet, inclure, export_id = await export_pdf_demande(projet_id, request)
        suivi = suivi_ouvert(export_id, projet_id, "pdf")
        res = await executer_suivi(request, suivi, export_pdf_executer, projet, inclure)
        return export_pdf.rapport(projet, res, inclure)

    @app.post("/api/projets/{projet_id}/export.pdf")
    async def export_pdf_fichier(projet_id: str, request: Request):
        projet, inclure, export_id = await export_pdf_demande(projet_id, request)
        suivi = suivi_ouvert(export_id, projet_id, "pdf")
        res = await executer_suivi(request, suivi, export_pdf_executer, projet, inclure)
        if res.octets is None:
            raise HTTPException(422, "Export PDF refusé : " + " ; ".join(a["message"] for a in res.avertissements if a["niveau"] == "bloquant")[:900])
        apres = projets.lire(reglages, projet_id)   # révision modifiée PENDANT l'export : le fichier ne correspond plus
        if apres is None or (apres.get("trame") or {}).get("revision") != (projet.get("trame") or {}).get("revision"):
            raise HTTPException(409, "La présentation a été enregistrée pendant l'export : relancez l'export.")
        ascii_, complet = export_pdf.nom_fichier(projet.get("name") or "Presentation")
        return Response(res.octets, media_type="application/pdf", headers={
            "Content-Disposition": f'attachment; filename="{ascii_}"; filename*=UTF-8\'\'{quote(complet)}',
            "Cache-Control": "no-store", "X-Trame-Pages": str(res.pages)})

    # -- export PowerPoint (P6-24) : désactivé par défaut (TRAME_EXPORT_PPTX) ----------
    async def export_demande(projet_id: str, request: Request) -> tuple[dict, dict]:
        if not reglages.export_pptx:
            raise HTTPException(503, "Export PowerPoint en attente de validation.")
        if not projets.ID_PROJET.fullmatch(projet_id or ""):
            raise HTTPException(404, "Présentation inconnue.")
        corps = await corps_json(request, 64 * 1024)
        revision = corps.get("revision")
        if type(revision) is not int or revision < 0:
            raise HTTPException(422, "revision : révision entière enregistrée attendue.")
        confirmations = corps.get("confirmations") or []
        if not isinstance(confirmations, list) or not all(isinstance(c, str) for c in confirmations):
            raise HTTPException(422, "confirmations : liste de codes attendue.")
        projet = projet_ou_404(projet_id)
        if (projet.get("trame") or {}).get("revision", 0) != revision:
            raise HTTPException(409, "Enregistrez la présentation avant d'exporter : la version enregistrée a changé.")
        fmt=corps.get('commentFormat','modern');crev=corps.get('commentRevision')
        if fmt not in ('modern','classic') or crev is not None and (type(crev) is not int or crev<0):raise HTTPException(422,'Format ou révision des commentaires invalide.')
        return projet, {"confirmations": confirmations,'commentFormat':fmt,'commentRevision':crev,"exportId":corps.get("exportId")}

    def preparer_export(projet: dict,demande=None):
        demande=demande or {}
        try:resultat = export_service.preparer(reglages, projet,demande.get('commentFormat','modern'),demande.get('commentRevision'))
        except projets.Conflit as exc:raise HTTPException(409,str(exc)) from exc
        erreur = next((a for a in resultat[0].avertissements if a["code"] == "erreur-interne"), None)
        if erreur:
            raise HTTPException(500, erreur["message"])
        return resultat

    @app.post("/api/projets/{projet_id}/export/rapport")
    async def export_rapport(projet_id: str, request: Request):
        projet, demande = await export_demande(projet_id, request)
        suivi = suivi_ouvert(demande["exportId"], projet_id, "pptx")
        plan, octets, ctx = await executer_suivi(request, suivi, preparer_export, projet, demande)   # P10-02 : hors boucle d'événements
        rapport = export_plan.rapport(projet, plan, ctx.limites)
        rapport["tailleOctets"] = len(octets) if octets else None
        rapport['commentaires']={'revision':ctx.comment_revision,'format':ctx.comment_format,'count':len(ctx.comment_entries or []),'orphelins':ctx.comment_orphans or []}
        return rapport

    @app.post("/api/projets/{projet_id}/export.pptx")
    async def export_fichier(projet_id: str, request: Request):
        projet, demande = await export_demande(projet_id, request)
        suivi = suivi_ouvert(demande["exportId"], projet_id, "pptx")
        plan, octets, ctx = await executer_suivi(request, suivi, preparer_export, projet, demande)   # P10-02 : hors boucle d'événements
        manque = [c for c in plan.confirmations if c not in demande["confirmations"]]
        if plan.bloquant or octets is None:
            trop = next((a for a in plan.avertissements if a["code"] in ("limite-slides", "limite-objets") or "trop lourd" in a["message"]), None)
            raise HTTPException(413 if trop else 422, "; ".join(a["message"] for a in plan.avertissements if a["niveau"] == "bloquant")[:900])
        if manque:
            raise HTTPException(422, "Confirmation requise avant l'export : " + ", ".join(manque) + ".")
        ascii_, complet = export_pptx.nom_fichier(projet.get("name") or "Presentation")
        return Response(octets, media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation", headers={
            "Content-Disposition": f'attachment; filename="{ascii_}"; filename*=UTF-8\'\'{quote(complet)}',
            "Cache-Control": "no-store", "X-Trame-Export-Mode": plan.mode})

    @app.get("/api/projets/{projet_id}/apercu")
    def apercu_projet(projet_id: str):
        """Première slide seule (aperçu de l'accueil) : le navigateur la dessine avec le rendu du Workspace."""
        projet = projet_ou_404(projet_id)
        return {"projectId": projet_id, "updatedAt": projet.get("updatedAt"), "slideSize": projet.get("slideSize"),
                "slide": projet["slides"][0] if projet["slides"] else None}

    @app.put("/api/projets/{projet_id}")
    async def enregistrer_projet(projet_id: str, request: Request):
        corps = await corps_json(request, reglages.taille_max_projet)
        try:
            base = corps.get("base")
            # Omission/null gardent le mode historique. Une révision fournie doit être
            # un entier JSON non négatif, jamais ignorée comme si elle était absente.
            if type(base) is float and base.is_integer():
                base = int(base)
            if base is not None and (type(base) is not int or base < 0):
                raise HTTPException(422, "base : révision entière non négative ou null attendue.")
            projet = projets.enregistrer(reglages, projet_id, corps.get("projet"), corps.get("auteur"),
                                         base, calculation_contract=corps.get('calculationContract'), formula_source_contract=corps.get('formulaSourceContract'))
        except projets.Conflit as exc:
            raise HTTPException(409, str(exc)) from exc
        except (projets.ProjetInvalide, AttributeError, TypeError) as exc:
            raise HTTPException(422, str(exc) or "Projet invalide.") from exc
        if projet is None:
            raise HTTPException(404, "Présentation inconnue.")
        return projet

    @app.delete("/api/projets/{projet_id}")
    def supprimer_projet(projet_id: str, auteur: str | None = None):
        """P9-11 : la présentation va à la corbeille (déplacement réversible) ; rien n'est effacé, dépôt d'import compris."""
        projet_ou_404(projet_id)
        try:
            if not projets.mettre_en_corbeille(reglages, projet_id, auteur):
                raise HTTPException(404, "Présentation inconnue.")
        except projets.Conflit as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"supprime": projet_id, "corbeille": True}

    @app.get("/api/corbeille")
    def lister_corbeille():
        return projets.lister_corbeille(reglages)

    @app.get("/api/corbeille/{projet_id}/apercu")
    def apercu_corbeille(projet_id: str):
        """Première slide d'une présentation de la corbeille (même forme que l'aperçu de l'accueil), lecture seule."""
        projet = projets.lire_corbeille(reglages, projet_id)
        if projet is None:
            raise HTTPException(404, "Présentation absente de la corbeille.")
        return {"projectId": projet_id, "updatedAt": projet.get("updatedAt"), "slideSize": projet.get("slideSize"),
                "slide": projet["slides"][0] if projet["slides"] else None}

    @app.post("/api/corbeille/{projet_id}/restaurer")
    def restaurer_projet(projet_id: str):
        try:
            resume = projets.restaurer(reglages, projet_id)
        except projets.Conflit as exc:
            raise HTTPException(409, str(exc)) from exc
        if resume is None:
            raise HTTPException(404, "Présentation absente de la corbeille.")
        return resume

    @app.post("/api/projets/{projet_id}/dupliquer")
    def dupliquer_projet(projet_id: str, corps: dict = Body(default={})):
        copie = projets.dupliquer(reglages, projet_id, corps.get("auteur"))
        if copie is None:
            raise HTTPException(404, "Présentation inconnue.")
        return projets.resume(copie)

    @app.put("/api/projets/{projet_id}/registre")
    def modifier_registre(projet_id: str, corps: dict = Body(...)):
        try:   # P9-11 D1 : `base` fourni et périmé → 409, rien écrit
            resume = projets.modifier_registre(reglages, projet_id, corps)
        except projets.Conflit as exc:
            raise HTTPException(409, str(exc)) from exc
        if resume is None:
            raise HTTPException(404, "Présentation inconnue.")
        return resume

    @app.get("/api/modeles")
    def lister_modeles():
        return projets.lister_modeles(reglages)

    @app.post("/api/modeles")
    async def enregistrer_modele(request: Request):
        corps = await corps_json(request, reglages.taille_max_projet)
        try:
            return projets.enregistrer_modele(reglages, corps.get("projet"), corps.get("nom"), corps.get("auteur"))
        except (projets.ProjetInvalide, AttributeError, TypeError, KeyError) as exc:
            raise HTTPException(422, str(exc) or "Projet invalide.") from exc

    @app.delete("/api/modeles/{modele_id}")
    def supprimer_modele(modele_id: str):
        if not projets.supprimer_modele(reglages, modele_id):
            raise HTTPException(404, "Modèle inconnu.")
        return {"supprime": modele_id}

    @app.get("/api/images/{nom}")
    def image(nom: str):
        chemin = projets.chemin_image(reglages, nom)
        if chemin is None:
            raise HTTPException(404, "Image inconnue.")
        # une image SVG ouverte seule ne doit rien pouvoir exécuter
        return FileResponse(chemin, media_type=projets.TYPES_IMAGE[chemin.suffix[1:]], headers={
            "Cache-Control": "private, max-age=604800, immutable",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})

    # -- données : lecture seule du DataLoader -------------------------------------

    def _dataloader(chemin: str, delai: float = 90.0):
        try:
            reponse = httpx.get(f"{reglages.dataloader_url}{chemin}", timeout=delai)
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"DataLoader injoignable : {exc}") from exc
        if reponse.status_code != 200:
            raise HTTPException(502 if reponse.status_code >= 500 else reponse.status_code,
                                f"DataLoader : {reponse.text[:200]}")
        return reponse.json()
    app.state.dataloader = _dataloader   # remplaçable dans les tests
    if reglages.demo:   # DataLoader simulé en mémoire (trame/demo.py) : aucun réseau
        from trame import demo
        app.state.dataloader = demo.dataloader

    @app.get("/api/donnees/catalogue")
    def catalogue(forcer: bool = False):
        return donnees.catalogue(lambda chemin: app.state.dataloader(chemin), reglages.duree_catalogue, forcer)

    @app.get("/api/donnees/points")
    def points(serie: str, n: int = 24, periodicite: str = "mensuelle"):
        if periodicite not in ("mensuelle", "brute"):
            raise HTTPException(422, "periodicite : « mensuelle » ou « brute ».")
        try:
            return {"seriesId": serie, "points": donnees.points(lambda c: app.state.dataloader(c), serie, n, periodicite)}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc

    # -- pages --------------------------------------------------------------------

    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

    @app.get("/")
    def page_accueil(request: Request):
        return page(request, "accueil", export_pdf=reglages.export_pdf, export_pptx=reglages.export_pptx)

    @app.get("/projets/{projet_id}")
    def page_workspace(request: Request, projet_id: str):
        projet = projet_ou_404(projet_id)
        return page(request, "workspace", projet_id=projet_id, titre=projet["name"], page_active="accueil",
                    tolerances=reglages.tolerances_observation, export_pdf=reglages.export_pdf,
                    export_pptx=reglages.export_pptx,
                    query_page=reglages.query_page if reglages.query_url else None)

    # V310 : mode présentation. Fenêtre présentateur (la présentation lui arrive de la salle, par BroadcastChannel),
    # puis salle autonome sur la version ENREGISTRÉE (lancée depuis l'accueil). Lecture seule.
    @app.get("/presentation/presentateur")
    def page_presentateur(request: Request):
        return page(request, "presentation", role="presentateur", titre="Présentateur")

    @app.get("/presentation/{projet_id}")
    def page_presentation(request: Request, projet_id: str):
        projet = projet_ou_404(projet_id)
        return page(request, "presentation", role="salle", projet=projet, titre=projet.get("name") or "Présentation")

    @app.get("/donnees")
    def page_donnees(request: Request):
        return page(request, "donnees")

    @app.get("/configuration")
    def page_configuration(request: Request):
        return page(request, "configuration")

    # anciennes adresses (visualiseur, magasin) : renvoyées vers l'atelier
    @app.get("/presentations")
    def ancienne_liste(request: Request):
        return RedirectResponse(f"{prefixe(request)}/", status_code=301)

    @app.get("/depots/{depot_id}")
    def ancien_visualiseur(request: Request, depot_id: str):
        manifeste = magasin.lire_depot(reglages, depot_id)
        if manifeste is None:
            raise HTTPException(404, "Présentation inconnue.")
        cible = f"/projets/{manifeste['projet_id']}" if manifeste.get("projet_id") else "/"
        return RedirectResponse(f"{prefixe(request)}{cible}", status_code=301)

    return app


app = creer_app()

if __name__ == "__main__":
    # au démarrage : reprise des dépôts d'avant l'atelier, puis lecture du catalogue (la première
    # ouverture du Workspace n'attend pas le DataLoader)
    def prechauffer():
        if app.state.reglages.demo:
            from trame import demo
            if demo.amorcer(app.state.reglages, app.state.lancer):
                print("Démo : deck d'exemple déposé, import en cours.")
        interrompus = magasin.recuperer_interrompus(app.state.reglages)   # TASK 18 : imports coupés par un arrêt
        if interrompus:
            print(f"{len(interrompus)} import(s) interrompu(s) : état final rétabli ({', '.join(interrompus)}).")
        repris = magasin.reprendre_anciens(app.state.reglages)
        if repris:
            print(f"{len(repris)} présentation(s) déposée(s) reprise(s) dans l'atelier.")
        try:
            donnees.catalogue(app.state.dataloader, app.state.reglages.duree_catalogue)
        except Exception as exc:   # DataLoader arrêté : le catalogue sera lu à la première demande
            print(f"Catalogue non préchargé : {exc}")
    threading.Thread(target=prechauffer, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=app.state.reglages.port)
