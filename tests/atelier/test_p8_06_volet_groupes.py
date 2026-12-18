"""P8-06 — volet de sélection et groupes (POC « Volet de sélection ») : fond violet et flèche des groupes, membres
dépliés, synchronisation volet ↔ Workspace, cadre violet global et contours violets des membres (repères d'édition
seulement), renommage par double-clic, membre modifié seul par double-clic sans dissocier, Ctrl+G / Ctrl+Maj+G depuis le
volet, suppression d'un membre, refus explicite d'un groupe dans un groupe (modèle à un niveau), F5 et export.
"""
import json
import os

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")   # export lu par Settings au lancement du serveur de ce module

from test_panneau_donnees import trame  # noqa: F401
from test_selection_alignement import atelier, els_serveur, enregistrer, selection, vider, volet  # noqa: F401
from test_personnalisation import noeud
from test_task07_avance import serveur
from test_p8_02_multiobjets import exporter

MEMBRES = ["el-courbe", "shape-b", "el-txt"]   # ordre de la slide (arrière → premier plan)
VIOLET = "rgb(66, 37, 184)"


def style(loc, prop):
    return loc.evaluate(f"n => getComputedStyle(n).{prop}")


def canvas(page):
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})


def test_p8_06_volet_groupes_synchronisation_renommage_membre_seul(atelier):
    page, pid = atelier
    vider(page)
    noeud(page, "shape-b").click()
    for i in ("el-txt", "el-courbe"):
        noeud(page, i).click(modifiers=["Control"])
    page.keyboard.press("Control+g")
    enregistrer(page)
    groupe = els_serveur(page, pid)
    gid = groupe["el-txt"]["groupId"]

    # 1. Volet : ligne de groupe violette, flèche, 3 membres dépliés dans l'ordre (premier plan en haut)
    pane, _ = volet(page)
    row = pane.locator(".dm-selpane__item--group")
    assert row.count() == 1 and row.get_attribute("aria-expanded") == "true"
    assert row.locator(".dm-selpane__name").inner_text() == "Groupe 1" and "3 objets" in row.inner_text()
    assert style(row, "borderLeftColor") == VIOLET and style(row, "backgroundColor") != style(pane.locator("[data-selection-id='shape-a']"), "backgroundColor")
    enfants = pane.locator(".dm-selpane__item--child")
    assert enfants.evaluate_all("ns => ns.map(n => n.dataset.selectionId)") == ["el-txt", "shape-b", "el-courbe"]
    assert "Dans le groupe" in enfants.first.inner_text()
    assert pane.locator("[data-selection-id='shape-a']").get_attribute("class") == "dm-selpane__item"   # indépendant inchangé
    assert "1 groupe" in pane.locator(".dm-selpane__count").inner_text()
    row.locator(".dm-selpane__caret").click()                              # replier / déplier
    assert row.get_attribute("aria-expanded") == "false" and enfants.count() == 0
    row.locator(".dm-selpane__caret").click()
    assert enfants.count() == 3

    # 2. Volet → Workspace : groupe sélectionné, cadre global ORANGE à poignées (O1, 10/11 : comme le POC, orange de
    #    sélection du Workspace), étiquette « Groupe », contour violet discret des membres
    pane.locator("[data-selection-id='shape-a']").click()
    ORANGE = style(noeud(page, "shape-a"), "outlineColor")                 # orange de sélection d'un objet seul
    assert ORANGE not in (VIOLET, "rgba(0, 0, 0, 0)")
    row.click()
    assert selection(page) == sorted(MEMBRES) and row.get_attribute("aria-pressed") == "true"
    cadre = page.locator(".dm-group-frame")
    assert style(cadre, "borderTopColor") == ORANGE and page.locator(".dm-group-handle").count() >= 4
    assert style(page.locator(".dm-group-handle").first, "borderTopColor") == ORANGE
    assert cadre.evaluate("n => getComputedStyle(n, '::before').content") == '"Groupe"'
    for i in MEMBRES:
        assert "dm-workspace-el--group-member" in noeud(page, i).get_attribute("class")
        assert style(noeud(page, i), "outlineColor") == "rgba(66, 37, 184, 0.45)"
    pane.locator("[data-selection-id='shape-a']").click()                  # objet indépendant
    assert selection(page) == ["shape-a"] and row.get_attribute("aria-pressed") == "false"
    assert page.locator(".dm-workspace-el--group-member").count() == 0
    # Workspace → volet
    noeud(page, "shape-b").click()
    assert selection(page) == sorted(MEMBRES) and row.get_attribute("aria-pressed") == "true"

    # 3. Renommer par double-clic ; Annuler / Rétablir
    row.locator(".dm-selpane__name").dblclick()
    champ = pane.locator(".dm-selpane__rename")
    champ.fill("En-tête")
    champ.press("Enter")
    assert pane.locator(".dm-selpane__item--group .dm-selpane__name").inner_text() == "En-tête"
    enregistrer(page)
    nomme = els_serveur(page, pid)
    assert all(nomme[i]["groupName"] == "En-tête" and nomme[i]["groupId"] == gid for i in MEMBRES)
    canvas(page)
    page.keyboard.press("Control+z")
    assert pane.locator(".dm-selpane__item--group .dm-selpane__name").inner_text() == "Groupe 1"
    page.keyboard.press("Control+y")
    assert pane.locator(".dm-selpane__item--group .dm-selpane__name").inner_text() == "En-tête"

    # 4. Double-clic sur un membre : lui seul, modifiable sans dissocier ; membre actif signalé dans le volet
    noeud(page, "el-txt").dblclick()
    page.wait_for_selector("[data-dm-element-id='el-txt'].dm-workspace-el--editing")
    assert selection(page) == ["el-txt"]
    assert pane.locator(".dm-selpane__item--child[data-selection-id='el-txt']").get_attribute("aria-current") == "true"
    assert page.locator(".dm-workspace-el--group-member").count() == 2           # les deux autres membres, en violet
    page.keyboard.press("Control+a")
    page.keyboard.type("Texte modifié dans le groupe")
    page.keyboard.press("Escape")                                          # fin de la saisie
    page.wait_for_function("() => !document.querySelector('.dm-workspace-el--editing')")
    enregistrer(page)
    edite = els_serveur(page, pid)
    assert "Texte modifié dans le groupe" in json.dumps(edite["el-txt"]["content"], ensure_ascii=False)
    assert all(edite[i]["groupId"] == gid for i in MEMBRES)
    for i in ("el-courbe", "shape-b"):
        assert edite[i] == nomme[i]
    assert selection(page) == ["el-txt"]
    noeud(page, "el-txt").focus()
    page.keyboard.press("Escape")                                          # retour au groupe
    assert selection(page) == sorted(MEMBRES)

    # 5. Groupe dans un groupe : refus explicite (modèle à un niveau), rien n'est aplati
    noeud(page, "shape-a").click(modifiers=["Control"])
    page.keyboard.press("Control+g")
    assert "Groupe dans un groupe" in page.locator(".dm-workspace-toast").last.inner_text()
    enregistrer(page)
    assert els_serveur(page, pid) == edite

    # 6. Ctrl+Maj+G depuis le volet, puis Annuler ; Ctrl+G depuis le volet
    row.click()
    row.focus()
    page.keyboard.press("Control+Shift+g")
    enregistrer(page)
    libres = els_serveur(page, pid)
    assert not any(libres[i].get("groupId") or libres[i].get("groupName") for i in MEMBRES)
    assert pane.locator(".dm-selpane__item--group").count() == 0
    canvas(page)
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert els_serveur(page, pid) == edite

    # 7. Supprimer un membre seul (double-clic dans le volet) : le groupe garde les deux autres
    pane.locator(".dm-selpane__item--child[data-selection-id='shape-b']").dblclick()
    assert selection(page) == ["shape-b"]
    noeud(page, "shape-b").focus()
    page.keyboard.press("Delete")
    enregistrer(page)
    reste = els_serveur(page, pid)
    assert "shape-b" not in reste and reste["el-txt"]["groupId"] == reste["el-courbe"]["groupId"] == gid
    canvas(page)
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert els_serveur(page, pid) == edite

    # 8. F5 : nom et hiérarchie relus
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-dessus']")
    pane, _ = volet(page)
    assert pane.locator(".dm-selpane__item--group .dm-selpane__name").inner_text() == "En-tête"

    # 9. Export : groupe natif nommé, aucun repère violet ni classe d'édition dans le modèle ou le PowerPoint
    modele = json.dumps(serveur(page, pid))
    assert "group-member" not in modele and "4225B8" not in modele.upper()
    z = exporter(page, pid)
    xml = z.read("ppt/slides/slide1.xml").decode("utf-8")
    assert "<p:grpSp>" in xml and 'name="En-tête"' in xml
    assert "4225B8" not in xml.upper()
