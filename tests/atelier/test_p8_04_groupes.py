"""P8-04 — regroupement des objets : écarts à la Phase 4 seulement (Ctrl+G / Ctrl+Maj+G, ordre interne du groupe,
groupe au premier plan / à l'arrière-plan, copier-coller sur une autre slide, F5, export PowerPoint en groupe natif).

Déplacement, rotation, redimensionnement à la poignée, Annuler/Rétablir, dissocier/regrouper par le ruban, suppression,
verrouillage et copie sur la même slide : preuves existantes de tests/atelier/test_phase4_groupes.py (non relancé ici).
"""
import os
import re

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")   # export lu par Settings au lancement du serveur de ce module

from test_panneau_donnees import trame  # noqa: F401
from test_selection_alignement import atelier, els_serveur, enregistrer, organiser, selection, vider  # noqa: F401
from test_personnalisation import noeud
from test_task07_avance import LIEE, serveur
from test_p8_02_multiobjets import comparable, exporter

MEMBRES = ["el-tab", "el-courbe", "shape-b", "el-txt"]   # ordre de la slide : le texte est devant le rectangle shape-b


def ordre(page, pid, slide=0):
    return [e["elementId"] for e in serveur(page, pid)["slides"][slide]["elements"]]


def compter(page, n):
    page.wait_for_function(f"() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === {n}")


def test_p8_04_ctrl_g_ordre_interne_plans_collage_autre_slide_f5_export(atelier):
    page, pid = atelier
    avant, ordre0 = els_serveur(page, pid), ordre(page, pid)
    interne = [i for i in ordre0 if i in MEMBRES]
    assert interne == MEMBRES

    # 1. Ctrl + clic puis Ctrl+G : un groupe, ordre interne conservé, membres contigus, rien d'autre ne change
    vider(page)
    noeud(page, "el-txt").click()
    for i in ("el-tab", "el-courbe", "shape-b"):
        noeud(page, i).click(modifiers=["Control"])
    page.keyboard.press("Control+g")
    page.wait_for_selector(".dm-group-frame")
    enregistrer(page)
    g = els_serveur(page, pid)
    gid = g["el-txt"]["groupId"]
    assert gid and all(g[i]["groupId"] == gid for i in MEMBRES)
    o = ordre(page, pid)
    k = o.index(MEMBRES[0])
    assert o[k:k + 4] == MEMBRES                                            # texte toujours devant le rectangle
    for i in avant:
        a, b = dict(avant[i]), dict(g[i])
        b.pop("groupId", None)
        assert a == b, i                                                   # propriétés, liaisons, positions inchangées
    page.keyboard.press("Control+g")                                       # déjà un groupe : aucun changement
    assert "déjà un groupe" in page.locator(".dm-workspace-toast").last.inner_text()

    # 2. Le groupe entier à l'arrière-plan puis au premier plan : ordre interne intact
    organiser(page, "Arrière-plan")
    enregistrer(page)
    assert ordre(page, pid)[:4] == MEMBRES
    organiser(page, "Premier plan")
    enregistrer(page)
    assert ordre(page, pid)[-4:] == MEMBRES
    plans = els_serveur(page, pid)

    # 3. Ctrl+C sur le groupe, collage sur la slide 2 : nouveau groupe, nouveaux identifiants, même ordre interne
    noeud(page, "shape-b").click()
    assert selection(page) == sorted(MEMBRES)
    page.keyboard.press("Control+c")
    page.locator("[data-ref=thumbList] .dm-workspace-thumb").nth(1).click()
    page.wait_for_selector("[data-dm-element-id='shape-s2']")
    page.keyboard.press("Control+v")
    compter(page, 5)
    enregistrer(page)
    s2 = serveur(page, pid)["slides"][1]["elements"]
    copies = s2[1:]
    assert [e["kind"] for e in copies] == [plans[i]["kind"] for i in MEMBRES]  # tableau, graphique, forme, texte (devant)
    assert len({e["groupId"] for e in copies}) == 1 and copies[0]["groupId"] not in (None, gid)
    assert not {e["elementId"] for e in copies} & set(avant)
    for src, cp in zip(MEMBRES, copies):
        assert comparable(cp) == comparable(plans[src]), src
        assert cp["locked"] is plans[src]["locked"]
        assert not ({b["bindingId"] for b in cp["bindings"]} & {b["bindingId"] for b in plans[src]["bindings"]})
    decal = {(round(cp["layout"]["x"] - plans[s]["layout"]["x"], 9), round(cp["layout"]["y"] - plans[s]["layout"]["y"], 9)) for s, cp in zip(MEMBRES, copies)}
    assert len(decal) == 1, decal                                           # positions relatives conservées
    assert copies[1]["bindings"][0]["seriesId"] == LIEE["seriesId"]
    assert els_serveur(page, pid) == plans                                 # slide 1 intacte

    # 4. Annuler / Rétablir du collage
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    compter(page, 1)
    page.keyboard.press("Control+y")
    compter(page, 5)
    enregistrer(page)
    assert serveur(page, pid)["slides"][1]["elements"] == s2

    # 5. F5 : le groupe collé reste un groupe (sélection d'un membre = groupe entier)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-dessus']")
    page.locator("[data-ref=thumbList] .dm-workspace-thumb").nth(1).click()
    noeud(page, copies[2]["elementId"]).click()
    assert selection(page) == sorted(e["elementId"] for e in copies)
    page.wait_for_selector(".dm-group-frame")

    # 6. Export PowerPoint : groupe natif éditable, enfants dans l'ordre (tableau, graphique, forme, texte au-dessus)
    z = exporter(page, pid)
    xml = z.read("ppt/slides/slide2.xml").decode("utf-8")
    grp = re.search(r"<p:grpSp>(.*)</p:grpSp>", xml, re.S)
    assert grp, xml[:500]
    enfants = re.findall(r"<p:(graphicFrame|sp|pic|grpSp)>", grp.group(1))
    assert enfants == ["graphicFrame", "graphicFrame", "sp", "sp"], enfants
    assert grp.group(1).count("<a:tbl>") == 1 and 'relationships/chart"' in z.read("ppt/slides/_rels/slide2.xml.rels").decode("utf-8")

    # 7. Ctrl+Maj+G : dissocier ; objets indépendants, ordre conservé ; Annuler regroupe
    noeud(page, copies[0]["elementId"]).click()
    page.keyboard.press("Control+Shift+g")
    enregistrer(page)
    libres = serveur(page, pid)["slides"][1]["elements"]
    assert [e["elementId"] for e in libres] == [e["elementId"] for e in s2] and not any(e.get("groupId") for e in libres)
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert serveur(page, pid)["slides"][1]["elements"] == s2
