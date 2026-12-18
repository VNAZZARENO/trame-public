"""P9-10 — bouton Coller scindé, options d'objets et contenu Windows (9 - PHASE 9.md, BUG FEATURES N°11).

Vrai serveur Trame (banc_phase4.ws), données synthétiques. Le menu de la flèche appelle les opérations P8-05 / P8-05.5
existantes (pasteObjects) : mêmes résultats que le menu contextuel (« Options de collage › »), adaptation au contenu
(objet seul, sélection multiple, contenu Windows simulé : tableau TSV, texte), Annuler / Rétablir, F5.
"""
import os
import re
from pathlib import Path

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, serveur
from test_selection_alignement import enregistrer

MENU = ".dm-workspace-menu:not([aria-hidden=true])"
ARROW = '.dm-workspace-ribbon [aria-label="Options de collage"]'
FORMES = """[['sh-a', .05, .62], ['sh-b', .25, .62]].map(([id, x, y]) => Object.assign(U.createElement('shape'),
  {elementId: id, name: id, layout: {x, y, width: .12, height: .12, rotation: 0}}))"""


def capture(page, nom):
    dossier = os.environ.get("TRAME_P9_PREUVES")
    if dossier:
        chemin = Path(dossier) / "captures"
        chemin.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(chemin / f"{nom}.png"), animations="disabled")


def tuile(page, label):
    return page.locator(MENU + " .dm-paste-menu__tile", has=page.locator(".dm-workspace-menu__label", has_text=re.compile("^" + re.escape(label) + "$"))).first


def fleche(page):
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(ARROW).click()
    page.locator(MENU + " .dm-paste-menu").wait_for()


def structure(page, pid):
    """Ordre des objets (nom, type) et cadres : ce que doivent produire ruban et menu contextuel, identifiants exceptés."""
    return [(e["name"], e["kind"], e["layout"]) for e in serveur(page, pid)["slides"][0]["elements"]]


def vider(page):
    page.keyboard.press("Escape")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})


def presse_papiers_windows(page, mime, texte):
    """Lecture du presse-papiers Windows simulée (navigator.clipboard.read), comme Excel ou un éditeur de texte."""
    page.evaluate("""([mime, texte]) => Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {
      read: async () => [{types: [mime], getType: async () => new Blob([texte], {type: mime})}], writeText: async () => {} }})""", [mime, texte])


def test_p9_10_coller_objets_parite_contenu_windows(ws):  # noqa: F811
    page, pid = ws(elements_de_test()[:1], ajouts=FORMES)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='sh-a']")
    # 1. Objet seul copié : options d'objets actives, cellules désactivées (pas de cellule cible)
    page.locator(".dm-workspace-slide [data-dm-element-id='sh-a']").click(position={"x": 10, "y": 10})
    page.keyboard.press("Control+c")
    vider(page)
    fleche(page)
    for label in ("Coller", "Coller au premier plan", "Coller à l’arrière-plan", "Toutes les slides — classique",
                  "Toutes les slides — premier plan", "Toutes les slides — arrière-plan", "Conserver la mise en forme source",
                  "Utiliser la mise en forme de destination"):
        expect(tuile(page, label)).to_be_enabled()
    for label in ("Valeurs uniquement", "Formules uniquement", "Formats uniquement", "Transposer les lignes et les colonnes"):
        expect(tuile(page, label)).to_be_disabled()
        assert "cellule" in tuile(page, label).get_attribute("title")
    capture(page, "P9-10-menu-objets")
    # 2. Parité ruban / menu contextuel : « Coller à l'arrière-plan » donne la même présentation
    avant = structure(page, pid)
    tuile(page, "Coller à l’arrière-plan").click()
    enregistrer(page)
    par_ruban = structure(page, pid)
    assert len(par_ruban) == len(avant) + 1 and par_ruban[0][0] == "sh-a" and par_ruban[1:] == avant   # derrière tout
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert structure(page, pid) == avant
    b = page.locator(".dm-workspace-slide").bounding_box()
    page.mouse.click(b["x"] + b["width"] * 0.5, b["y"] + b["height"] * 0.45, button="right")
    page.locator(MENU + " .dm-workspace-menu__item", has=page.locator(".dm-workspace-menu__label", has_text="Options de collage")).last.click()
    page.locator(MENU + " .dm-workspace-menu__item", has=page.locator(".dm-workspace-menu__label", has_text="Coller à l’arrière-plan")).last.click()
    enregistrer(page)
    assert structure(page, pid) == par_ruban                                     # même opération, même résultat
    page.keyboard.press("Control+z"); page.keyboard.press("Control+y")
    enregistrer(page)
    assert structure(page, pid) == par_ruban
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='sh-a']")
    assert structure(page, pid) == par_ruban                                     # F5
    # 3. Sélection multiple copiée : objets actifs ; destination désactivée (mise en forme d'un seul objet)
    page.locator(".dm-workspace-slide [data-dm-element-id='sh-b']").click(position={"x": 10, "y": 10})
    page.locator(".dm-workspace-slide [data-dm-element-id='el-tab']").click(position={"x": 4, "y": 4}, modifiers=["Control"])
    page.keyboard.press("Control+c")
    vider(page)
    fleche(page)
    expect(tuile(page, "Coller au premier plan")).to_be_enabled()
    expect(tuile(page, "Utiliser la mise en forme de destination")).to_be_disabled()
    capture(page, "P9-10-menu-selection-multiple")
    page.keyboard.press("Escape")
    # 4. Contenu Windows (Excel simulé, TSV) avec une cellule cible : valeurs actives, formules et objets désactivés
    presse_papiers_windows(page, "text/plain", "1\t2\n=A1\t4")
    page.locator(".dm-workspace-slide [data-dm-element-id='el-tab'] td[data-dm-row=r1][data-dm-col=c2]").click()
    fleche(page)
    expect(tuile(page, "Valeurs uniquement")).to_be_enabled()
    expect(tuile(page, "Formules uniquement")).to_be_disabled()
    assert "jamais" in tuile(page, "Formules uniquement").get_attribute("title")
    expect(tuile(page, "Coller au premier plan")).to_be_disabled()
    capture(page, "P9-10-menu-contenu-windows-excel")
    page.keyboard.press("Escape")
    # 5. Texte Windows sans cellule cible : texte seul actif, options de cellules et d'objets désactivées
    presse_papiers_windows(page, "text/plain", "Bonjour")
    vider(page)
    fleche(page)
    expect(tuile(page, "Coller en texte seul")).to_be_enabled()
    expect(tuile(page, "Valeurs uniquement")).to_be_disabled()
    expect(tuile(page, "Coller au premier plan")).to_be_disabled()
    capture(page, "P9-10-menu-texte-windows")
    page.keyboard.press("Escape")
    assert structure(page, pid) == par_ruban                                     # aucune ouverture de menu n'écrit
