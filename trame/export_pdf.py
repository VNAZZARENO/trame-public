"""Export PDF (Phase 6, P6-PDF-01 / 02) : révision ENREGISTRÉE d'un projet → PDF fidèle au Workspace.

Chemin retenu (P6-PDF-01) : la page d'impression `templates/impression.html` dessine chaque slide avec le moteur PUR du
Workspace (workspace-render.js, celui des miniatures) ; un navigateur sans interface (Playwright, Edge ou Chromium)
l'imprime en PDF : une page par slide au format exact de la slide, texte sélectionnable, graphiques SVG vectoriels.
Aucun second moteur graphique, aucun Office, aucune dépendance à l'export PowerPoint.

Isolement : la page est servie EN MÉMOIRE au navigateur (origine fictive). Seuls les fichiers statiques du moteur et
les images du magasin (`projets.chemin_image`) sont servis ; toute autre requête est bloquée et signalée. Aucun appel
au DataLoader : les valeurs imprimées sont celles de la révision enregistrée. Aucun fichier temporaire.
"""
from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from config import BASE_DIR

from . import export_suivi, projets

ORIGINE = "http://trame-export.invalid"
STATIQUES = {"css/atelier/jetons.css", "css/atelier/tableaux-graphiques.css", "css/atelier/workspace.css", "css/atelier/workspace-theme.css",
             "js/atelier/contrats.js", "js/atelier/conditional-format.js", "js/atelier/table-render.js", "js/atelier/axis-x.js", "js/atelier/chart-render.js", "js/atelier/image-crop.js",
             "js/atelier/workspace-render.js", "js/atelier/impression.js"}
TYPES = {".css": "text/css; charset=utf-8", ".js": "application/javascript; charset=utf-8"}
_journal = logging.getLogger("trame.export_pdf")
_un_a_la_fois = threading.Semaphore(1)   # E8 : un rendu navigateur à la fois (ressources bornées)
_gabarits = Environment(loader=FileSystemLoader(BASE_DIR / "templates"), autoescape=select_autoescape(["html"]))


class ExportPdfImpossible(Exception):
    """Export refusé ou en échec (message destiné à l'utilisateur) ; `statut` = code HTTP proposé."""

    def __init__(self, message: str, statut: int = 422):
        super().__init__(message)
        self.statut = statut


@dataclass
class Resultat:
    octets: bytes | None
    pages: int = 0
    pages_detail: list = field(default_factory=list)
    avertissements: list = field(default_factory=list)
    duree_s: float = 0.0
    masquees: int = 0

    @property
    def bloquant(self) -> bool:
        return any(a["niveau"] == "bloquant" for a in self.avertissements)


def _taille_ok(projet: dict) -> bool:
    s = projet.get("slideSize") or {}
    return all(isinstance(s.get(k), (int, float)) and 100 <= s[k] <= 5000 for k in ("widthPt", "heightPt"))


_cache: dict = {}            # (projet, révision, masquées) -> (instant, Resultat) : contrôle puis téléchargement = un seul rendu
_CACHE_S, _CACHE_MAX = 300, 4
_cache_verrou = threading.Lock()


def generer(reglages, projet: dict, inclure_masquees: bool, suivi=None) -> Resultat:
    """PDF de la révision enregistrée `projet` (déjà lue), avec le compte rendu du contrôle préalable.
    Le PDF n'est renvoyé que si aucun avertissement n'est bloquant. Même révision et même choix : résultat réutilisé
    (5 min au plus, 4 entrées), jamais pour une autre révision.
    P10-02 : `suivi` (export_suivi.Suivi) reçoit les étapes réelles ; une annulation lève ExportAnnule, rien n'est
    mis en cache et le navigateur d'impression est fermé."""
    suivi = suivi if suivi is not None else export_suivi.courant()
    cle = (projet.get("projectId"), (projet.get("trame") or {}).get("revision"), (projet.get("updatedAt")), inclure_masquees)
    with _cache_verrou:
        vu = _cache.get(cle)
        if vu and time.monotonic() - vu[0] < _CACHE_S:
            if suivi is not None:
                suivi.marquer("finalisation")
            return vu[1]
    res = _generer(reglages, projet, inclure_masquees, suivi)
    with _cache_verrou:
        if suivi is not None:   # annulation arrivée pendant page.pdf() ou après : rien en cache, jamais une réussite
            suivi.verifier()    # (sous le verrou : une annulation plus tardive purge le cache via `oublier`, après l'ajout)
        for k in [k for k, v in _cache.items() if time.monotonic() - v[0] >= _CACHE_S]:
            del _cache[k]
        while len(_cache) >= _CACHE_MAX:
            del _cache[min(_cache, key=lambda k: _cache[k][0])]
        _cache[cle] = (time.monotonic(), res)
    return res


def oublier(projet_id: str) -> int:
    """P10-02 : export abandonné par l'utilisateur → PDF déjà produits pour cette présentation retirés du cache."""
    with _cache_verrou:
        cles = [k for k in _cache if k[0] == projet_id]
        for k in cles:
            del _cache[k]
    return len(cles)


def _place(reglages, suivi) -> bool:
    """Un rendu navigateur à la fois (E8) ; avec suivi : attente interruptible par l'annulation."""
    if suivi is None:
        return _un_a_la_fois.acquire(timeout=reglages.export_pdf_delai)
    fin = time.monotonic() + reglages.export_pdf_delai
    while True:
        suivi.verifier()
        if _un_a_la_fois.acquire(timeout=0.2):
            return True
        suivi.marquer("attente")
        if time.monotonic() >= fin:
            return False


def _generer(reglages, projet: dict, inclure_masquees: bool, suivi=None) -> Resultat:
    debut = time.monotonic()
    if suivi is not None:
        suivi.marquer("preparation")
    avert: list = []
    for e in projets.erreurs(projet)[:20]:
        avert.append({"niveau": "bloquant", "code": "projet-invalide", "message": e, "slideId": None, "elementId": None})
    from . import export_graphiques as _G   # D8-B/C : même blocage que PowerPoint, avant le rendu
    for d in _G.diagnostics_empilement(projet, inclure_masquees):
        avert.append({"niveau": "bloquant", "code": "empilement-ambigu", "message": d["message"], "slideId": d["slideId"], "elementId": d["elementId"]})
    from . import pit as _pit   # P11-08 (C2) : avertissement INFORMATIF (aucun blocage, aucune actualisation), comme l'export PowerPoint
    _a = _pit.avertissement(projet)
    if _a:
        avert.append(_a)
    if not _taille_ok(projet):
        avert.append({"niveau": "info", "code": "format-defaut", "message": "Format de slide absent : 16:9 (960 × 540 pt), comme le Workspace.",
                      "slideId": None, "elementId": None})
    slides = [s for s in projet.get("slides") or [] if inclure_masquees or not s.get("hidden")]
    if len(slides) > reglages.export_pdf_pages_max:
        raise ExportPdfImpossible(f"{len(slides)} pages : au-delà de la limite configurée ({reglages.export_pdf_pages_max}).", 413)
    if any(a["niveau"] == "bloquant" for a in avert):
        return Resultat(None, avertissements=avert, masquees=sum(1 for s in projet.get("slides") or [] if s.get("hidden")))
    html = _gabarits.get_template("impression.html").render(titre=projet.get("name") or "Présentation",
                                                            donnees={"projet": projet, "inclureMasquees": inclure_masquees})
    if not _place(reglages, suivi):
        raise ExportPdfImpossible("Un autre export PDF est en cours : réessayez dans un instant.", 503)
    try:
        octets, rapport, bloquees = _imprimer(reglages, html, suivi)
    finally:
        _un_a_la_fois.release()
    avert += rapport.get("avertissements") or []
    for u in bloquees:
        avert.append({"niveau": "bloquant", "code": "ressource-bloquee", "message": f"Ressource externe refusée par l'export : {u[:120]}",
                      "slideId": None, "elementId": None})
    if octets and len(octets) > reglages.export_pdf_taille_max:
        raise ExportPdfImpossible(f"PDF produit trop lourd ({len(octets) // 1024 // 1024} Mo) : au-delà de la limite configurée "
                                  f"({reglages.export_pdf_taille_max // 1024 // 1024} Mo).", 413)
    res = Resultat(octets, rapport.get("pages", 0), rapport.get("pagesDetail") or [], avert, round(time.monotonic() - debut, 2),
                   sum(1 for s in projet.get("slides") or [] if s.get("hidden")))
    if res.bloquant:
        res.octets = None
    return res


def _imprimer(reglages, html: str, suivi=None):
    """Navigateur sans interface : page servie en mémoire, ressources du moteur seulement, impression PDF.
    P10-02 : points de contrôle d'annulation avant le lancement, après le chargement, pendant l'attente du rendu
    (attente découpée en pas de 250 ms) et avant l'impression ; le navigateur est fermé dans tous les cas."""
    try:
        from playwright.sync_api import Error as ErreurNavigateur, TimeoutError as DelaiNavigateur, sync_playwright
    except ImportError as exc:   # dépendance d'exécution absente : refus explicite, jamais un PDF vide
        raise ExportPdfImpossible("Moteur d'impression PDF indisponible sur ce serveur (Playwright non installé).", 503) from exc
    statiques = BASE_DIR / "static"
    bloquees: list = []

    def router(route):
        url = route.request.url
        if url == ORIGINE + "/impression":
            return route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html)
        if url.startswith(ORIGINE + "/static/"):
            rel = url[len(ORIGINE) + len("/static/"):].split("?")[0]
            if rel in STATIQUES:
                chemin = statiques / rel
                return route.fulfill(status=200, content_type=TYPES[Path(rel).suffix], body=chemin.read_bytes())
        m = re.fullmatch(re.escape(ORIGINE) + r"/(?:projets/)?api/images/([0-9a-f]{24}\.(?:png|jpg|gif|webp|svg))", url)
        if m:
            chemin = projets.chemin_image(reglages, m.group(1))
            if chemin is not None:
                return route.fulfill(status=200, content_type=projets.TYPES_IMAGE[chemin.suffix[1:]], body=chemin.read_bytes())
            return route.fulfill(status=404, body=b"")
        if not url.startswith("data:"):
            bloquees.append(url)
        return route.abort()

    def point(etape):
        if suivi is not None:
            suivi.marquer(etape)

    try:
        point("generation")
        with sync_playwright() as pw:
            navigateur = pw.chromium.launch(channel=reglages.export_pdf_navigateur or None)
            try:
                ctx = navigateur.new_context(java_script_enabled=True, offline=False, service_workers="block")
                page = ctx.new_page()
                erreurs_page: list = []
                page.on("pageerror", lambda e: erreurs_page.append(str(e)[:300]))
                page.route("**/*", router)
                point("generation")
                page.goto(ORIGINE + "/impression", wait_until="load", timeout=reglages.export_pdf_delai * 1000)
                fin = time.monotonic() + reglages.export_pdf_delai
                while True:   # sans suivi : une seule attente, comme avant P10-02
                    point("generation")
                    reste = max(1, int((fin - time.monotonic()) * 1000))
                    try:
                        page.wait_for_function("() => window.__trameImpression && window.__trameImpression.pret",
                                               timeout=min(250, reste) if suivi is not None else reglages.export_pdf_delai * 1000)
                        break
                    except DelaiNavigateur:
                        if suivi is None or time.monotonic() >= fin:
                            raise
                rapport = page.evaluate("() => window.__trameImpression.pret")
                for e in erreurs_page:
                    rapport.setdefault("avertissements", []).append({"niveau": "bloquant", "code": "erreur-rendu", "message": "Erreur du moteur de "
                                                                     f"rendu : {e}", "slideId": None, "elementId": None})
                point("finalisation")
                octets = page.pdf(print_background=True, prefer_css_page_size=True)   # non interruptible
                if suivi is not None:
                    suivi.verifier()   # annulée pendant l'impression : PDF abandonné, navigateur fermé ci-dessous
            finally:
                navigateur.close()
    except ExportPdfImpossible:
        raise
    except ErreurNavigateur as exc:
        ident = uuid.uuid4().hex[:12]
        _journal.exception("export PDF %s", ident)
        raise ExportPdfImpossible(f"Génération du PDF impossible (navigateur d'impression, journal {ident}).", 500) from exc
    return octets, rapport, bloquees


def nom_fichier(nom: str) -> tuple[str, str]:
    import unicodedata
    propre = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", nom or "Presentation").strip() or "Presentation"
    simple = propre.translate(str.maketrans({"—": "-", "–": "-", "’": "'", "«": "", "»": "", " ": " ", " ": " "}))
    ascii_ = " ".join(unicodedata.normalize("NFKD", simple).encode("ascii", "ignore").decode().split()) or "Presentation"
    return ascii_[:120] + ".pdf", propre[:120] + ".pdf"


def rapport(projet: dict, res: Resultat, inclure_masquees: bool) -> dict:
    """Contrôle préalable (JSON) : demande de validation."""
    return {"projectId": projet.get("projectId"), "revision": (projet.get("trame") or {}).get("revision"),
            "pages": res.pages, "pagesDetail": res.pages_detail, "slides": len(projet.get("slides") or []),
            "masquees": res.masquees, "inclureMasquees": inclure_masquees,
            "choixMasqueesRequis": res.masquees > 0, "avertissements": res.avertissements,
            "exportable": not res.bloquant and res.octets is not None, "tailleOctets": len(res.octets) if res.octets else None,
            "dureeSecondes": res.duree_s}
