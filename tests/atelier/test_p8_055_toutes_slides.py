"""P8-05.5 — « Coller sur toutes les slides » (classique, premier plan, arrière-plan) : une copie indépendante par slide,
slide d'origine comprise, aux coordonnées exactes de la source (sans décalage) ; groupes nommés recréés sur chaque slide
avec de nouveaux identifiants ; ordre interne conservé ; UN SEUL Undo / Redo ; F5 ; export ; une seule slide ; refus
atomique quand une slide n'a pas le même format."""
import copy
import os
import re

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")

from test_panneau_donnees import trame  # noqa: F401
from test_selection_alignement import atelier, enregistrer, vider  # noqa: F401
from test_personnalisation import noeud
from test_task07_avance import serveur
from test_p8_02_multiobjets import comparable, exporter
from test_p8_05_collage_plans import choisir

GEO = ("x", "y", "width", "height", "rotation")


def put(page, pid, model, base):
    r = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid, data={"projet": model, "base": base, "auteur": "Test"})
    assert r.ok, r.text()[:300]
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-dessus']")


def toutes(page, mode):
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator('[aria-label="Options de collage"]').first.click()   # P9-10 : flèche du bouton Coller
    choisir(page, "Toutes les slides — " + mode)                      # P9-10 : icône directe (plus de sous-menu)


def slides(page, pid):
    return serveur(page, pid)["slides"]


def test_p8_055_coller_sur_toutes_les_slides_trois_modes_un_seul_undo(atelier):
    page, pid = atelier
    model = serveur(page, pid)
    m = copy.deepcopy(model)
    els = m["slides"][0]["elements"]
    txt = next(e for e in els if e["elementId"] == "el-txt")
    els.remove(txt)
    els.insert(next(i for i, e in enumerate(els) if e["elementId"] == "shape-b") + 1, txt)   # texte devant le rectangle
    for e in els:
        if e["elementId"] in ("shape-b", "el-txt"):
            e.update(groupId="grp-logo", groupName="Logo")
    s3 = page.evaluate("() => DeckMaker.utils.createBlankSlide()")
    s3["elements"] = [dict(copy.deepcopy(m["slides"][1]["elements"][0]), elementId="shape-s3")]
    m["slides"].append(s3)
    put(page, pid, m, model["trame"]["revision"])
    avant = slides(page, pid)
    assert len(avant) == 3
    src = {e["elementId"]: e for e in avant[0]["elements"]}

    # 1. Groupe « Logo » (rectangle + texte) → toutes les slides, classique : même position, groupe indépendant par slide
    vider(page)
    noeud(page, "shape-b").click()
    page.keyboard.press("Control+c")
    toutes(page, "classique")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 11")   # collage asynchrone (lecture du presse-papiers)
    assert "sur les 3 slides" in page.locator(".dm-workspace-toast").last.inner_text()
    enregistrer(page)
    apres = slides(page, pid)
    gids, ids = set(), set()
    for s0, s1 in zip(avant, apres):
        anciens = {e["elementId"] for e in s0["elements"]}
        assert s1["elements"][:len(s0["elements"])] == s0["elements"]       # existants intacts, copies au-dessus
        cp = [e for e in s1["elements"] if e["elementId"] not in anciens]
        assert [e["kind"] for e in cp] == ["shape", "text"]                 # ordre interne conservé
        assert cp[0]["groupId"] == cp[1]["groupId"] != "grp-logo" and all(e["groupName"] == "Logo" for e in cp)
        for e, o in zip(cp, ("shape-b", "el-txt")):
            assert {k: e["layout"][k] for k in GEO} == {k: src[o]["layout"][k] for k in GEO}   # coordonnées exactes
            assert comparable(e) == comparable(src[o])
        gids.add(cp[0]["groupId"])
        ids |= {e["elementId"] for e in cp}
    assert len(gids) == 3 and len(ids) == 6                               # aucun identifiant réutilisé
    assert apres[0]["slideId"] == avant[0]["slideId"] and len(apres) == 3  # aucune slide créée

    # 2. UN SEUL Undo annule les 3 slides ; UN SEUL Redo les rétablit
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert slides(page, pid) == avant
    page.keyboard.press("Control+y")
    enregistrer(page)
    assert slides(page, pid) == apres
    page.keyboard.press("Control+z")
    enregistrer(page)

    # 3. Arrière-plan : le groupe derrière tous les objets de chaque slide, texte toujours devant le rectangle
    noeud(page, "shape-b").click()
    toutes(page, "arrière-plan")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 11")   # collage asynchrone (lecture du presse-papiers)
    enregistrer(page)
    for s0, s1 in zip(avant, slides(page, pid)):
        assert [e["kind"] for e in s1["elements"][:2]] == ["shape", "text"] and s1["elements"][2:] == s0["elements"]
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert slides(page, pid) == avant

    # 4. Objet seul → premier plan : au-dessus de tout, position exacte (sans décalage), sur chaque slide
    vider(page)
    noeud(page, "shape-a").click()
    page.keyboard.press("Control+c")
    toutes(page, "premier plan")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 10")   # collage asynchrone (lecture du presse-papiers)
    enregistrer(page)
    final = slides(page, pid)
    for s0, s1 in zip(avant, final):
        assert s1["elements"][:-1] == s0["elements"]
        assert {k: s1["elements"][-1]["layout"][k] for k in GEO} == {k: src["shape-a"]["layout"][k] for k in GEO}

    # 5. F5 et export : une copie par slide, groupes natifs intacts
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-dessus']")
    assert slides(page, pid) == final
    z = exporter(page, pid)
    assert z.read("ppt/slides/slide1.xml").decode("utf-8").count('name="Logo"') == 1   # le groupe d'origine

    # 6. Une seule slide : collage exact sur cette slide, message explicite
    m1 = copy.deepcopy(final)
    one = copy.deepcopy(serveur(page, pid))
    one["slides"] = [m1[0]]
    put(page, pid, one, serveur(page, pid)["trame"]["revision"])
    seule = slides(page, pid)
    dessus = final[0]["elements"][-1]["elementId"]                      # copie exacte, posée sur shape-a
    noeud(page, dessus).click()
    page.keyboard.press("Control+c")
    toutes(page, "classique")
    page.wait_for_function(f"() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === {len(seule[0]['elements']) + 1}")
    assert "sur la seule slide" in page.locator(".dm-workspace-toast").last.inner_text()
    enregistrer(page)
    assert len(slides(page, pid)) == 1 and len(slides(page, pid)[0]["elements"]) == len(seule[0]["elements"]) + 1

    # 7. Une slide d'un autre format : refus explicite, aucune slide modifiée (opération atomique)
    mix = copy.deepcopy(serveur(page, pid))
    autre = page.evaluate("() => DeckMaker.utils.createBlankSlide()")
    autre["orientation"] = "portrait"
    mix["slides"].append(autre)
    put(page, pid, mix, mix["trame"]["revision"])
    etat = slides(page, pid)
    noeud(page, etat[0]["elements"][-1]["elementId"]).click()            # copie de l'étape 6, au-dessus
    page.keyboard.press("Control+c")
    toutes(page, "premier plan")
    assert "refusé" in page.locator(".dm-workspace-toast").last.inner_text()
    page.wait_for_timeout(300)
    assert slides(page, pid) == etat
    assert re.search(r"Aucune slide modifiée", page.locator(".dm-workspace-toast").last.inner_text())
