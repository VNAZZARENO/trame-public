"""P8-05 — collage spécial des objets : Coller (classique), Coller au premier plan, Coller à l'arrière-plan, depuis le menu
Coller du ruban Accueil et le menu contextuel (« Options de collage › »). Objet seul, sélection multiple, groupe rectangle
+ texte, groupe tableau + graphique reliés : ordre interne conservé, nouveaux identifiants, propriétés et liaisons
conservées, Undo/Redo, F5, export PowerPoint natif."""
import os
import re

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")

from test_panneau_donnees import trame  # noqa: F401
from test_selection_alignement import atelier, els_serveur, enregistrer, selection, vider  # noqa: F401
from test_personnalisation import noeud
from test_task07_avance import LIEE, serveur
from test_p8_02_multiobjets import comparable, exporter

MENU = ".dm-workspace-menu:not(.dm-anim-sortie):not([aria-hidden=true])"


def ordre(page, pid):
    return [e["elementId"] for e in serveur(page, pid)["slides"][0]["elements"]]


def choisir(page, label):
    menu = page.locator(MENU).last
    menu.locator(".dm-workspace-menu__item", has=page.locator(".dm-workspace-menu__label", has_text=re.compile("^" + re.escape(label) + "$"))).click()


def ruban(page, label):
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator('[aria-label="Options de collage"]').first.click()
    choisir(page, label)


def contexte(page, label):
    b = page.locator(".dm-workspace-slide").bounding_box()
    page.mouse.click(b["x"] + b["width"] * 0.47, b["y"] + b["height"] * 0.18, button="right")   # fond de slide
    choisir(page, "Options de collage")
    choisir(page, label)


def grouper(page, *ids):
    vider(page)
    noeud(page, ids[0]).click()
    for i in ids[1:]:
        noeud(page, i).click(modifiers=["Control"])
    page.keyboard.press("Control+g")


def nouveaux(page, pid, avant):
    return [e for e in serveur(page, pid)["slides"][0]["elements"] if e["elementId"] not in avant]


def verifier_copies(copies, sources, avant):
    for cp, src in zip(copies, sources):
        assert comparable(cp) == comparable(avant[src]), src
        assert cp["locked"] is avant[src]["locked"]
        assert not ({b["bindingId"] for b in cp["bindings"]} & {b["bindingId"] for b in avant[src]["bindings"]})


def test_p8_05_premier_plan_arriere_plan_ruban_contexte_groupes_undo_f5_export(atelier):
    page, pid = atelier
    # 0. Presse-papiers vide : refus explicite, rien n'est collé
    vierge = serveur(page, pid)["slides"]
    page.get_by_role("tab", name="Accueil", exact=True).click()   # P9-10 : option désactivée (raison en infobulle) plutôt qu'un refus après clic
    page.locator('[aria-label="Options de collage"]').first.click()
    tuile = page.locator(MENU).last.locator(".dm-workspace-menu__item", has=page.locator(".dm-workspace-menu__label", has_text=re.compile("^Coller au premier plan$")))
    assert tuile.is_disabled() and "vide" in tuile.get_attribute("title")
    page.keyboard.press("Escape")
    assert serveur(page, pid)["slides"] == vierge
    grouper(page, "shape-b", "el-txt")                                     # groupe rectangle + texte (texte devant)
    grouper(page, "el-tab", "el-courbe")                                   # groupe tableau + graphique reliés
    enregistrer(page)
    base = els_serveur(page, pid)
    o0 = ordre(page, pid)
    assert o0[-2:] == ["shape-b", "el-txt"] and o0[:2] == ["el-tab", "el-courbe"]

    # 1. Groupe rectangle + texte → ruban « Coller à l'arrière-plan » : derrière tout, texte toujours devant le rectangle
    vider(page)
    noeud(page, "shape-b").click()
    page.keyboard.press("Control+c")
    ruban(page, "Coller à l’arrière-plan")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 11")
    assert "à l’arrière-plan" in page.locator(".dm-workspace-toast").last.inner_text()
    enregistrer(page)
    arr = serveur(page, pid)["slides"][0]["elements"]
    c1 = arr[:2]
    assert [e["kind"] for e in c1] == ["shape", "text"]                    # ordre interne jamais inversé
    assert c1[0]["groupId"] == c1[1]["groupId"] not in (None, base["shape-b"]["groupId"])
    assert [e["elementId"] for e in arr[2:]] == o0 and {e["elementId"]: e for e in arr[2:]} == base   # originaux intacts
    verifier_copies(c1, ["shape-b", "el-txt"], base)
    assert selection(page) == sorted(e["elementId"] for e in c1)
    # Annuler / Rétablir : une seule étape
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert els_serveur(page, pid) == base and ordre(page, pid) == o0
    page.keyboard.press("Control+y")
    enregistrer(page)
    assert serveur(page, pid)["slides"][0]["elements"] == arr

    # 2. Groupe tableau + graphique → clic droit « Options de collage › Coller au premier plan » : devant tout
    avant = els_serveur(page, pid)
    vider(page)
    noeud(page, "el-courbe").click()
    page.keyboard.press("Control+c")
    contexte(page, "Coller au premier plan")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 13")
    enregistrer(page)
    av = serveur(page, pid)["slides"][0]["elements"]
    c2 = av[-2:]
    assert [e["kind"] for e in c2] == ["table", "chart"] and c2[0]["groupId"] == c2[1]["groupId"]
    assert len({e["groupId"] for e in av if e.get("groupId")}) == 4        # 4 groupes distincts, aucun identifiant partagé
    verifier_copies(c2, ["el-tab", "el-courbe"], base)
    liee = [b for b in c2[0]["bindings"] if b["seriesId"] == LIEE["seriesId"]]
    assert len(liee) == 1 and liee[0]["bindingId"] in [c["bindingId"] for r in c2[0]["content"]["rows"] for c in r["cells"].values()]
    assert c2[1]["bindings"][0]["seriesId"] == LIEE["seriesId"]
    assert {k: v for k, v in els_serveur(page, pid).items() if k in avant} == avant

    # 3. Objet seul : Ctrl+V classique inchangé (juste après la source) ; ruban « premier plan » : au-dessus de tout
    avant = els_serveur(page, pid)
    vider(page)
    noeud(page, "shape-a").click()
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 14")   # collage asynchrone (lecture du presse-papiers)
    enregistrer(page)
    o = ordre(page, pid)
    seul = [i for i in o if i not in avant]
    assert len(seul) == 1 and o.index(seul[0]) == o.index("shape-a") + 1
    ruban(page, "Coller au premier plan")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 15")   # collage asynchrone (lecture du presse-papiers)
    enregistrer(page)
    o = ordre(page, pid)
    haut = [i for i in o if i not in avant and i != seul[0]]
    assert len(haut) == 1 and o[-1] == haut[0]

    # 4. Sélection multiple (non groupée) → arrière-plan : ordre global des objets copiés conservé
    avant = els_serveur(page, pid)
    vider(page)
    noeud(page, "shape-c").click()
    noeud(page, "shape-rot").click(modifiers=["Control"])
    page.keyboard.press("Control+c")
    ruban(page, "Coller à l’arrière-plan")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 17")   # collage asynchrone (lecture du presse-papiers)
    enregistrer(page)
    multi = serveur(page, pid)["slides"][0]["elements"][:2]
    assert [e["name"] for e in multi] == [avant["shape-c"]["name"], avant["shape-rot"]["name"]]
    assert not any(e.get("groupId") for e in multi)

    etat = serveur(page, pid)["slides"]

    # 6. F5 puis export : groupes natifs, tableaux et graphiques éditables
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-dessus']")
    assert serveur(page, pid)["slides"] == etat
    z = exporter(page, pid)
    xml = z.read("ppt/slides/slide1.xml").decode("utf-8")
    assert xml.count("<p:grpSp>") == 4 and xml.count("<a:tbl>") == 2
    assert len(re.findall(r'relationships/chart"', z.read("ppt/slides/_rels/slide1.xml.rels").decode("utf-8"))) == 2
