"""P8-02 — sélection multiple (Ctrl + glisser, Ctrl + clic) puis Ctrl+C / Ctrl+V de plusieurs objets, dans la vraie
application Trame (Edge). Formes, zone de texte, tableau (cellule reliée au faux DataLoader) et graphique relié.

Un seul scénario regroupé (PC lent) : sélection, copie, collage, positions relatives, identifiants, originaux intacts,
liaisons, ordre de superposition, Annuler / Rétablir, enregistrement, F5, copie éditable et export PowerPoint.
"""
import io
import os
import re
import zipfile

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")   # export lu par Settings au lancement du serveur de ce module

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_selection_alignement import atelier, els_serveur, enregistrer, organiser, selection, vider  # noqa: F401
from test_personnalisation import noeud
from test_task07_avance import LIEE, serveur

IDS = ["el-tab", "el-courbe", "shape-a", "shape-b", "el-txt"]   # ordre de la slide (superposition)


def ctrl_glisser(page, a, b):
    s = page.locator(".dm-workspace-slide").bounding_box()
    pt = lambda f: (s["x"] + s["width"] * f[0], s["y"] + s["height"] * f[1])
    page.keyboard.down("Control")
    page.mouse.move(*pt(a))
    page.mouse.down()
    page.mouse.move(*pt(b), steps=8)
    page.mouse.up()
    page.keyboard.up("Control")


def sans_ids(node, refs):
    """Contenu comparable : chaque bindingId remplacé par sa position dans la liste des liaisons de l'élément."""
    if isinstance(node, list):
        return [sans_ids(n, refs) for n in node]
    if isinstance(node, dict):
        return {k: (refs.get(v, "?") if k in ("bindingId", "sourceBindingId") else sans_ids(v, refs)) for k, v in node.items()}
    return node


def comparable(e):
    refs = {b["bindingId"]: i for i, b in enumerate(e["bindings"])}
    liaisons = [{k: v for k, v in b.items() if k != "bindingId"} for b in e["bindings"]]
    return e["kind"], e["name"], e["style"], sans_ids(e["content"], refs), liaisons, e["layout"]["width"], e["layout"]["height"], e["layout"]["rotation"]


def ordre(page, pid):
    return [e["elementId"] for e in serveur(page, pid)["slides"][0]["elements"]]


def exporter(page, pid):
    """Export PowerPoint réel de la version enregistrée (route export.pptx, confirmations du rapport)."""
    rev = page.evaluate(f"async () => (await (await fetch('api/projets/{pid}')).json()).trame.revision")
    body = {"revision": rev, "confirmations": []}
    rapport = page.evaluate("async ([u, b]) => { const r = await fetch(u, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b)}); return [r.status, await r.json()]; }",
                            [f"api/projets/{pid}/export/rapport", body])
    assert rapport[0] == 200, rapport
    body["confirmations"] = list(rapport[1].get("confirmationsRequises") or [])
    octets = page.evaluate("async ([u, b]) => { const r = await fetch(u, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b)}); if (!r.ok) return [r.status, await r.text()]; return [r.status, Array.from(new Uint8Array(await r.arrayBuffer()))]; }",
                           [f"api/projets/{pid}/export.pptx", body])
    assert octets[0] == 200, octets[1][:300] if isinstance(octets[1], str) else octets[0]
    return zipfile.ZipFile(io.BytesIO(bytes(octets[1])))


def test_p8_02_selection_copier_coller_plusieurs_objets(atelier):
    page, pid = atelier
    avant = els_serveur(page, pid)
    ordre_avant = ordre(page, pid)

    # 1. Ctrl + glisser depuis le vide : shape-a et shape-b entièrement inclus, rien d'autre
    vider(page)
    ctrl_glisser(page, (0.01, 0.37), (0.47, 0.67))
    assert selection(page) == ["shape-a", "shape-b"]
    # 2. Ctrl + clic : objets éloignés (tableau en haut à gauche, graphique en haut à droite, texte en bas)
    for i in ("el-tab", "el-courbe", "el-txt"):
        noeud(page, i).click(modifiers=["Control"])
    assert selection(page) == sorted(IDS)
    ruban = page.locator(".dm-workspace-ribbon")
    page.get_by_role("tab", name="Accueil", exact=True).click()
    assert ruban.get_by_role("button", name="Copier", exact=True).is_enabled()
    assert ruban.get_by_role("button", name="Couper", exact=True).is_disabled()      # T05.18 inchangé

    # 3. Ctrl+C puis Ctrl+V
    noeud(page, "el-txt").focus()
    page.keyboard.press("Control+c")
    assert "5 objets copiés" in page.locator(".dm-workspace-toast").last.inner_text()
    page.keyboard.press("Control+v")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 14")
    assert "5 objets collés" in page.locator(".dm-workspace-toast").last.inner_text()
    enregistrer(page)
    apres = els_serveur(page, pid)
    copies_ids = [i for i in ordre(page, pid) if i not in avant]
    assert len(copies_ids) == 5 and len(set(copies_ids)) == 5
    assert selection(page) == sorted(copies_ids)                                      # la copie est sélectionnée

    # originaux strictement inchangés (identifiants, liaisons, propriétés, positions)
    assert {k: apres[k] for k in avant} == avant
    # copies : collées au premier plan, dans l'ordre de superposition d'origine
    assert ordre(page, pid) == ordre_avant + copies_ids
    copies = [apres[i] for i in copies_ids]
    for src, cp in zip([avant[i] for i in IDS], copies):
        assert comparable(cp) == comparable(src), src["elementId"]                    # dimensions, mises en forme, contenu, séries
        assert not ({b["bindingId"] for b in cp["bindings"]} & {b["bindingId"] for b in src["bindings"]})
        assert cp["locked"] is False and not cp.get("groupId")
    # positions relatives conservées : même décalage pour tous les objets
    decal = {(round(cp["layout"]["x"] - avant[i]["layout"]["x"], 9), round(cp["layout"]["y"] - avant[i]["layout"]["y"], 9)) for i, cp in zip(IDS, copies)}
    assert len(decal) == 1 and decal != {(0, 0)}, decal
    # liaisons DataLoader : graphique et cellule reliée gardent la série, avec leur propre bindingId
    tab_c, courbe_c = copies[0], copies[1]
    liees = [x for x in tab_c["bindings"] if x["seriesId"] == LIEE["seriesId"]]
    assert len(liees) == 1 and liees[0]["universeId"] == LIEE["universeId"]
    refs = [c["bindingId"] for r in tab_c["content"]["rows"] for c in r["cells"].values()]
    assert liees[0]["bindingId"] in refs and liees[0]["bindingId"] not in {x["bindingId"] for x in avant["el-tab"]["bindings"]}
    assert courbe_c["bindings"][0]["seriesId"] == LIEE["seriesId"]
    assert courbe_c["content"]["series"][0]["bindingId"] == courbe_c["bindings"][0]["bindingId"] != "b-c1"
    assert avant["el-courbe"]["bindings"][0]["seriesId"] == apres["el-courbe"]["bindings"][0]["seriesId"] == LIEE["seriesId"]

    # 4. Annuler / Rétablir : un seul pas d'historique pour tout le collage
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 9")
    enregistrer(page)
    assert els_serveur(page, pid) == avant
    page.keyboard.press("Control+y")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 14")
    enregistrer(page)
    assert els_serveur(page, pid) == apres

    # 5. F5 : copies rechargées et rendues (graphique et tableau compris)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-dessus']")
    for i in copies_ids:
        assert noeud(page, i).count() == 1, i
    assert noeud(page, copies_ids[1]).locator("svg, canvas").count() >= 1             # graphique copié dessiné

    # 6. copie réellement éditable et indépendante : flèche sur la copie de shape-a seule
    cp_a = copies_ids[2]
    vider(page)
    noeud(page, cp_a).click()
    page.keyboard.press("ArrowRight")
    enregistrer(page)
    fin = els_serveur(page, pid)
    assert fin[cp_a]["layout"]["x"] > apres[cp_a]["layout"]["x"]
    assert {k: fin[k] for k in avant} == avant

    # 7. Export PowerPoint éditable : 2 tableaux et 2 graphiques natifs sur la slide
    z = exporter(page, pid)
    slide1 = z.read("ppt/slides/slide1.xml").decode("utf-8")
    assert slide1.count("<a:tbl>") == 2
    rels = z.read("ppt/slides/_rels/slide1.xml.rels").decode("utf-8")
    assert len(re.findall(r"relationships/chart\"", rels)) == 2, rels


def test_p8_02_d1_verrouillage_d_origine_conserve(atelier):
    """D1, option B validée : objet verrouillé → copie verrouillée ; déverrouillé → copie déverrouillée."""
    page, pid = atelier
    vider(page)
    noeud(page, "shape-a").click()
    organiser(page, "Verrouiller la position et la taille")
    enregistrer(page)
    avant = els_serveur(page, pid)
    assert avant["shape-a"]["locked"] is True and avant["shape-b"]["locked"] is False and avant["el-courbe"]["locked"] is False
    sources = ["el-courbe", "shape-a", "shape-b"]                        # ordre de la slide
    vider(page)
    noeud(page, "shape-b").click()
    for i in ("shape-a", "el-courbe"):                                   # Ctrl + clic : le verrouillé est sélectionnable
        noeud(page, i).click(modifiers=["Control"])
    assert selection(page) == sorted(sources)
    noeud(page, "shape-b").focus()
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 12")
    enregistrer(page)
    apres = els_serveur(page, pid)
    copies_ids = [i for i in ordre(page, pid) if i not in avant]
    assert len(copies_ids) == 3
    assert {k: apres[k] for k in avant} == avant                         # originaux intacts
    copies = [apres[i] for i in copies_ids]
    for s, cp in zip(sources, copies):
        assert cp["locked"] is avant[s]["locked"], s                     # D1
        assert comparable(cp) == comparable(avant[s]), s
        assert not ({b["bindingId"] for b in cp["bindings"]} & {b["bindingId"] for b in avant[s]["bindings"]})
    decal = {(round(cp["layout"]["x"] - avant[s]["layout"]["x"], 9), round(cp["layout"]["y"] - avant[s]["layout"]["y"], 9)) for s, cp in zip(sources, copies)}
    assert len(decal) == 1 and decal != {(0, 0)}, decal
    assert copies[0]["bindings"][0]["seriesId"] == LIEE["seriesId"]

    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 9")
    enregistrer(page)
    assert els_serveur(page, pid) == avant
    page.keyboard.press("Control+y")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 12")
    enregistrer(page)
    assert els_serveur(page, pid) == apres

    page.reload()                                                        # F5 : état de verrouillage relu
    page.wait_for_selector(f"[data-dm-element-id='{copies_ids[1]}']")
    assert els_serveur(page, pid) == apres
    z = exporter(page, pid)
    rels = z.read("ppt/slides/_rels/slide1.xml.rels").decode("utf-8")
    assert len(re.findall(r"relationships/chart\"", rels)) == 2, rels
