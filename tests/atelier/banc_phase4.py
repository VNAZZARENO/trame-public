"""Banc commun de la phase 4 (agent 1) : VRAI serveur FastAPI Trame (uvicorn, port libre vérifié hors 7023 / 7033,
dossier data/ temporaire, faux DataLoader de test_panneau_donnees) et Edge via Playwright.

Chaque page échoue à la fermeture sur toute erreur JavaScript, erreur de console ou réponse HTTP ≥ 400 ; les appels
d'API réellement faits par l'interface sont relevés (méthode, chemin, statut) pour être vérifiés par les tests.
Données entièrement synthétiques (elements_de_test : tableau relié à une série fictive « ZZ… XX », graphiques).
"""
import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame réel et faux DataLoader
from test_task07_avance import CREER, elements_de_test, serveur

PORTS_INTERDITS = {7023, 7033}   # serveurs personnels


@pytest.fixture
def ws(navigateur, trame):  # noqa: F811
    """ws(elements=None, largeur=1600, hauteur=950) -> (page, pid) : Workspace ouvert sur un projet neuf."""
    assert int(trame.rsplit(":", 1)[1]) not in PORTS_INTERDITS
    contextes, erreurs, http = [], [], []

    def ouvrir(elements=None, largeur=1600, hauteur=950, ajouts=None):
        """ajouts : expression JS (U = DeckMaker.utils) donnant des éléments créés par l'application, ajoutés au banc."""
        contexte = navigateur.new_context(viewport={"width": largeur, "height": hauteur})
        contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        contextes.append(contexte)
        page = contexte.new_page()
        page.on("pageerror", lambda e: erreurs.append("pageerror " + str(e)))
        page.on("console", lambda m: erreurs.append("console " + m.text) if m.type == "error" else None)
        page.on("response", lambda r: http.append((r.request.method, r.url.split(trame, 1)[-1], r.status)))
        page.goto(f"{trame}/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate("async ([els, js]) => { const U = DeckMaker.utils; const extra = js ? (new Function('U', 'return (' + js + ')'))(U) : [];"
                            f" return ({CREER})(els.concat(extra)); }}", [elements if elements is not None else elements_de_test(), ajouts])
        page.goto(f"{trame}/projets/{pid}")
        page.wait_for_selector(".dm-workspace-slide")
        page.http = http
        return page, pid

    yield ouvrir
    for c in contextes:
        c.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"
    echecs = [h for h in http if h[2] >= 400]
    assert not echecs, f"Réponses HTTP en erreur : {echecs}"


# Lot B : formes placées pour que chaque cible d'alignement soit unique (aucune autre ligne à moins de 20 px).
# sh-c est verrouillée ; sh-d est tournée de 30° ; le tableau relié el-tab (elements_de_test()[0]) reste en haut à gauche.
FORMES_LOT_B = """[['sh-a', .50, .45, .10, .10, 0, false], ['sh-b', .65, .45, .10, .10, 0, false], ['sh-c', .80, .45, .10, .10, 0, true],
  ['sh-d', .30, .86, .12, .08, 30, false], ['sh-e', .05, .66, .10, .10, 0, false]].map(([id, x, y, width, height, rotation, locked]) =>
  Object.assign(U.createElement('shape'), {elementId: id, name: id, locked, layout: {x, y, width, height, rotation}, content: {shapeType: 'rect'}}))"""


def scene_lot_b(ws, **kw):
    """(page, pid) : tableau relié + 5 formes du lot B."""
    return ws([elements_de_test()[0]], ajouts=FORMES_LOT_B, **kw)


def boite_slide(page):
    return page.locator(".dm-workspace-slide").bounding_box()


def point(page, fx, fy):
    """Coordonnées écran d'un point de la slide donné en fractions."""
    b = boite_slide(page)
    return b["x"] + fx * b["width"], b["y"] + fy * b["height"]


def selection(page):
    return sorted(page.evaluate("() => [...document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--selected')].map(n => n.dataset.dmElementId)"))


def cadre(projet, eid):
    return next(e for s in projet["slides"] for e in s["elements"] if e["elementId"] == eid)["layout"]


def projet_serveur(page, pid):
    return serveur(page, pid)


def geometries(projet):
    """elementId -> layout, toutes slides : ce qu'un geste purement visuel ne doit jamais changer."""
    return {e["elementId"]: e["layout"] for s in projet["slides"] for e in s["elements"]}


def puts(page):
    """Enregistrements réellement envoyés par l'interface (PUT /api/projets/…) et leurs statuts."""
    return [h for h in page.http if h[0] == "PUT" and "/api/projets/" in h[1]]
