"""Clôture du Batch 4 (P8-05.5, option A du 10/11/2026) — contrôles complémentaires, données synthétiques :
A. un vrai logo (image PNG TRAME) collé sur toutes les slides : position et dimensions exactes, copies indépendantes,
   un seul Undo / Redo, F5, export (une image native par slide) ;
B. présentation de 10 slides : une copie par slide, identifiants uniques, aucune duplication involontaire ;
C. option A : mêmes dimensions = collage ; une slide d'un autre format = refus explicite, aucune slide modifiée,
   historique inchangé (le Ctrl+Z suivant annule l'opération précédente, pas un collage fantôme) ;
D. groupe nommé contenant un objet verrouillé (arrière-plan) et plusieurs objets non groupés (premier plan)."""
import base64
import copy
import os
import struct
import zlib

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")

from test_panneau_donnees import trame  # noqa: F401
from test_selection_alignement import atelier, enregistrer, vider  # noqa: F401
from test_personnalisation import noeud
from test_task07_avance import serveur
from test_p8_02_multiobjets import comparable, exporter
from test_p8_05_collage_plans import choisir
from test_p8_055_toutes_slides import put, toutes

GEO = ("x", "y", "width", "height", "rotation")
N = 10


def png(w=8, h=4, rgb=(204, 144, 23)):
    ligne = b"\x00" + bytes(rgb) * w
    brut = zlib.compress(ligne * h)
    bloc = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + bloc(b"IDAT", brut) + bloc(b"IEND", b"")


def compte(page, n):
    page.wait_for_function(f"() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === {n}")


def nouveaux(avant, apres):
    """Par slide : éléments ajoutés (absents de l'état d'avant), dans l'ordre de la slide."""
    return [[e for e in s1["elements"] if e["elementId"] not in {x["elementId"] for x in s0["elements"]}] for s0, s1 in zip(avant, apres)]


def undo_redo(page, pid, avant, apres):
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert serveur(page, pid)["slides"] == avant                          # UN Undo : toutes les slides
    page.keyboard.press("Control+y")
    enregistrer(page)
    assert serveur(page, pid)["slides"] == apres                          # UN Redo : toutes les slides


def test_p8_055_cloture_logo_dix_slides_option_a_groupe_verrouille(atelier):
    page, pid = atelier
    model = serveur(page, pid)
    m = copy.deepcopy(model)
    s0 = m["slides"][0]["elements"]
    logo = page.evaluate("() => DeckMaker.utils.createElement('image')")
    logo.update(elementId="img-logo", name="Logo Acme AM (synthétique)",
                layout={"x": 0.86, "y": 0.02, "width": 0.10, "height": 0.08, "rotation": 0})
    logo["content"].update(src="data:image/png;base64," + base64.b64encode(png()).decode(), alt="Logo", fileName="logo.png")
    s0.append(logo)                                                        # au premier plan : cliquable
    for e in s0:
        if e["elementId"] in ("shape-dessous", "shape-dessus"):           # groupe nommé, un membre verrouillé
            e.update(groupId="grp-bandeau", groupName="Bandeau")
            if e["elementId"] == "shape-dessous":
                e["locked"] = True
    gabarit = m["slides"][1]["elements"][0]
    while len(m["slides"]) < N:
        s = page.evaluate("() => DeckMaker.utils.createBlankSlide()")
        s["elements"] = [dict(copy.deepcopy(gabarit), elementId=f"shape-s{len(m['slides']) + 1}")]
        m["slides"].append(s)
    put(page, pid, m, model["trame"]["revision"])
    base = serveur(page, pid)["slides"]
    assert len(base) == N
    src = {e["elementId"]: e for e in base[0]["elements"]}
    n0 = len(base[0]["elements"])

    # A + B + C (mêmes dimensions) : logo sur les 10 slides, classique
    vider(page)
    noeud(page, "img-logo").click()
    page.keyboard.press("Control+c")
    toutes(page, "classique")
    compte(page, n0 + 1)
    assert f"sur les {N} slides" in page.locator(".dm-workspace-toast").last.inner_text()
    enregistrer(page)
    a = serveur(page, pid)["slides"]
    ajout = nouveaux(base, a)
    assert [len(x) for x in ajout] == [1] * N                              # une copie par slide, aucune duplication
    ids = [x[0]["elementId"] for x in ajout]
    assert len(set(ids)) == N and "img-logo" not in ids                   # identifiants uniques
    for x in ajout:
        c = x[0]
        assert c["kind"] == "image" and {k: c["layout"][k] for k in GEO} == {k: src["img-logo"]["layout"][k] for k in GEO}
        assert c["content"] == src["img-logo"]["content"] and comparable(c) == comparable(src["img-logo"])
    for s_b, s_a in zip(base, a):                                          # existants intacts
        assert [e for e in s_a["elements"] if e["elementId"] != ids[base.index(s_b)]] == s_b["elements"]
    undo_redo(page, pid, base, a)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-dessus']")
    assert serveur(page, pid)["slides"] == a                               # F5
    z = exporter(page, pid)
    for i in range(N):
        xml = z.read(f"ppt/slides/slide{i + 1}.xml").decode("utf-8")
        assert xml.count("<p:pic>") == (2 if i == 0 else 1), i              # image native ; slide 1 : original + copie

    # D1 : groupe « Bandeau » (membre verrouillé) → arrière-plan sur les 10 slides
    vider(page)
    noeud(page, "shape-dessus").click()
    page.keyboard.press("Control+c")
    toutes(page, "arrière-plan")
    compte(page, n0 + 3)
    enregistrer(page)
    d = serveur(page, pid)["slides"]
    gids = set()
    for s_a, s_d in zip(a, d):
        cp = s_d["elements"][:2]
        assert s_d["elements"][2:] == s_a["elements"]
        assert [c["name"] for c in cp] == [src["shape-dessous"]["name"], src["shape-dessus"]["name"]]   # ordre interne
        assert [c["locked"] for c in cp] == [True, False]                  # verrou d'origine (P8-02 D1)
        assert cp[0]["groupId"] == cp[1]["groupId"] != "grp-bandeau" and all(c["groupName"] == "Bandeau" for c in cp)
        gids.add(cp[0]["groupId"])
    assert len(gids) == N                                                  # un groupe indépendant par slide, aucun sous-groupe
    undo_redo(page, pid, a, d)

    # D2 : plusieurs objets non groupés (forme + logo) → premier plan, propriétés conservées
    vider(page)
    noeud(page, "shape-a").click()
    noeud(page, ids[0]).click(modifiers=["Control"])                     # copie exacte du logo, posée dessus
    page.keyboard.press("Control+c")
    toutes(page, "premier plan")
    compte(page, n0 + 5)
    enregistrer(page)
    p = serveur(page, pid)["slides"]
    for s_d, s_p in zip(d, p):
        cp = s_p["elements"][-2:]
        assert s_p["elements"][:-2] == s_d["elements"]
        assert [comparable(c) for c in cp] == [comparable(src["shape-a"]), comparable(src["img-logo"])]
        assert not any(c.get("groupId") for c in cp)

    # C : option A — une slide d'un autre format → refus explicite, aucune slide modifiée, historique inchangé
    page.keyboard.press("Control+m")                                       # nouvelle slide vide (après la slide 1)
    page.wait_for_function(f"() => document.querySelectorAll('[data-ref=thumbList] .dm-workspace-thumb').length === {N + 1}")
    for onglet in ("Affichage", "Insertion", "Accueil", "Disposition"):
        tab = page.get_by_role("tab", name=onglet, exact=True)
        if not tab.count():
            continue
        tab.click()
        bouton = page.locator('.dm-workspace-ribbon [aria-label="Orientation de la slide"]')
        if bouton.count() and bouton.first.is_visible():
            break
    bouton.first.click()
    choisir(page, "Portrait")
    enregistrer(page)
    portrait = serveur(page, pid)["slides"]
    assert portrait[1]["orientation"] == "portrait" and not portrait[1]["elements"]
    page.locator("[data-ref=thumbList] .dm-workspace-thumb").nth(0).click()
    noeud(page, p[0]["elements"][-1]["elementId"]).click()                # objet du dessus (copie exacte de D2)
    page.keyboard.press("Control+c")
    toutes(page, "classique")
    toast = page.locator(".dm-workspace-toast").last.inner_text()
    assert "refusé" in toast and "Aucune slide modifiée" in toast and "format" in toast
    page.wait_for_timeout(300)
    enregistrer(page)
    assert serveur(page, pid)["slides"] == portrait                         # aucune slide modifiée, aucun collage partiel
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")                                       # annule l'orientation : le refus n'a rien empilé
    enregistrer(page)
    remis = serveur(page, pid)["slides"]
    assert remis[1].get("orientation", "landscape") == "landscape" and len(remis) == N + 1
    assert [s["elements"] for s in remis] == [s["elements"] for s in portrait]
