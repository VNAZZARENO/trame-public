"""Phase 3, TASK 10 — dimensions stables des tableaux, dans la vraie application Trame (Edge), données synthétiques.

1. Saisie et dimensions : une ligne vide a la hauteur des autres et une saisie (courte ou longue) ne redistribue rien ;
   une police plus grande qui tient ne change aucune ligne ; dans un cadre serré, le cadre grandit juste assez ;
   Annuler / Rétablir rendent exactement la géométrie.
2. Intégrité : tableau importé plus haut que son cadre (fusion, cellule reliée) affiché compacté sans rien masquer ni
   rien écrire ; tableau verrouillé dont le cadre ne change jamais (police, hauteur de ligne), débordement signalé ;
   enregistrement, rechargement, valeurs et liaisons inchangées.
"""
import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_task07_avance import CREER, LIEE, _b, _el, atelier, el_serveur, td, valeurs_et_liaisons  # noqa: F401
from test_tableaux_excel import onglet
from test_tableaux_dimensions_bordures import enregistrer, glisser, tableau_entier
from aides_ruban import RUBAN

MESURE = """id => { const n = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}']`), t = n.querySelector('table');
  const r = x => x.getBoundingClientRect(), b = r(n).bottom;
  return {el: r(n).height, table: r(t).height, rows: [...t.rows].map(x => r(x).height),
          scale: r(document.querySelector('.dm-workspace-slide')).width / 960,
          masquees: [...t.querySelectorAll('th, td')].filter(c => c.textContent.trim() && (r(c).bottom > b + 1 || c.scrollHeight > c.clientHeight + 1)).length,
          signale: n.querySelector('.dm-workspace-el__body').classList.contains('dm-workspace-table-host--overflow'),
          marge: parseFloat(getComputedStyle(t.querySelector('td')).paddingTop)}; }"""
NATUREL = lambda fs: fs * 1.2 + 4.75   # hauteur d'une ligne de texte (table-render.js › naturalHeights)


def mesure(page, eid="el-tab"):
    return page.evaluate(MESURE, eid)


def cellule(page, eid, row, col):
    return noeud(page, eid).locator(f"td[data-dm-row='{row}'][data-dm-col='{col}']")


def saisir(page, row, col, texte):
    td(page, row, col).dblclick()
    page.keyboard.press("Control+a")
    page.keyboard.type(texte)
    page.keyboard.press("Enter")


def taille(page, pt):
    onglet(page, "Accueil")
    page.locator(f"{RUBAN} select[aria-label='Taille (pt)']").select_option(pt)


def egales(hauteurs, tol=0.5):
    return max(hauteurs) - min(hauteurs) < tol


def test_saisie_police_et_cadre_sans_redistribution_ni_coupure(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    m0 = mesure(page)
    assert egales(m0["rows"][1:]), m0                     # r3 vide : avant TASK 10, 16,9 pt contre 63,5 pt
    saisir(page, "r3", "c1", "x")                         # saisie courte dans la ligne vide
    # P7-20 (décision, 05/11/2026) : un texte trop long revient désormais à la ligne, comme dans PowerPoint ; la règle
    # TASK 10 « une ligne, texte entier en info-bulle » est remplacée (couverte par test_p7_20_auto_workspace.py). Ce test garde
    # son intention : une saisie qui TIENT dans sa part ne redistribue rien et ne coupe rien.
    saisir(page, "r1", "c3", "Note courte")
    m1 = mesure(page)
    assert all(abs(a - b) < 0.5 for a, b in zip(m1["rows"], m0["rows"])) and m1["el"] == m0["el"], (m0, m1)
    assert td(page, "r1", "c3").get_attribute("title").startswith("Note courte")
    td(page, "r2", "c1").click()
    taille(page, "28")                                    # tient dans sa part : aucune ligne ne change
    m2 = mesure(page)
    assert egales(m2["rows"][1:]) and abs(m2["rows"][1] - m0["rows"][1]) < 0.5 and m2["masquees"] == 0, m2
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["layout"] == avant["layout"]
    tableau_entier(page)
    h = noeud(page, "el-tab").locator(".dm-workspace-handle[data-dir='s']").bounding_box()
    # P8-10 (8 - PHASE 8.md, N°10) : un cadre impossible, même à 2 pt et marges nulles, est REFUSÉ explicitement (avant :
    # il s'arrêtait au texte, réagrandissement silencieux) ; rien n'est modifié
    glisser(page, h["x"] + 3, h["y"] + 3, 0, -400)
    assert "Tableau trop petit" in page.locator(".dm-workspace-toast").last.inner_text()
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["layout"] == avant["layout"] and mesure(page)["masquees"] == 0
    # cadre serré posé au ruban (hauteur exacte du texte) : point de départ des vérifications TASK 10 qui suivent
    inset = page.evaluate("e=>DeckMaker.workspace.tables.frameBorderInsetPt(e)", avant)  # demi-traits externes réservés (P5-07)
    champ = page.locator(f"{RUBAN} input[aria-label='Hauteur (cm)']")
    for nom in ("Disposition", "Accueil", "Création de tableau", "Format"):
        if champ.is_visible(): break
        if page.locator(".dm-workspace-ribbon__tabs [role=tab]", has_text=nom).count(): onglet(page, nom)
    champ.fill(f"{(NATUREL(11) * 3 + NATUREL(28) + inset) / 72 * 2.54:.5f}"); champ.press("Enter")
    enregistrer(page)
    e1 = el_serveur(page, pid, "el-tab")
    assert abs(e1["layout"]["height"] * 540 - (NATUREL(11) * 3 + NATUREL(28) + inset)) < 0.1 and mesure(page)["masquees"] == 0
    td(page, "r1", "c1").click()
    taille(page, "20")                                    # ne tient plus : le cadre grandit juste assez, vers le bas
    m3 = mesure(page)
    assert m3["masquees"] == 0 and m3["table"] <= m3["el"] + 1.5 and not m3["signale"], m3
    enregistrer(page)
    e2 = el_serveur(page, pid, "el-tab")
    assert abs(e2["layout"]["height"] * 540 - (NATUREL(11) * 2 + NATUREL(20) + NATUREL(28) + inset)) < 0.1
    assert {k: e2["layout"][k] for k in ("x", "y", "width")} == {k: e1["layout"][k] for k in ("x", "y", "width")}
    annuler(page)                                         # un pas : police ET cadre
    enregistrer(page)
    e3 = el_serveur(page, pid, "el-tab")
    assert e3["layout"] == e1["layout"] and e3["style"] == e1["style"]
    annuler(page, "Control+y")
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab") == e2
    assert [b for b in e2["bindings"]] == avant["bindings"] and e2["content"]["rows"][0]["cells"]["c2"] == avant["content"]["rows"][0]["cells"]["c2"]


# -- 2. Intégrité ----------------------------------------------------------------------------------------------------

def elements_integrite():
    style = lambda fs: {"fontFamily": "Calibri", "fontSizePt": fs, "headerBackground": "#1D4274", "headerColor": "#FFFFFF",
                        "bodyColor": "#101828", "borderColor": "#DFE4EA", "zebra": False, "showHeader": True,
                        "columnStyles": {c: {"align": "left", "widthRatio": None, "format": {"kind": "text", "decimals": 0, "currency": None}} for c in ("c1", "c2", "c3")}}
    colonnes = [{"columnKey": c, "header": h} for c, h in (("c1", "Fonds"), ("c2", "Perf."), ("c3", "Note"))]
    lignes = [{"rowKey": f"r{i}", "cells": {"c1": {"value": f"ZZ Fonds {i}", "bindingId": None}, "c2": {"value": 1.5 + i, "bindingId": f"b{i}"},
                                             "c3": {"value": "", "bindingId": None}}} for i in range(1, 12)]
    lignes.append({"rowKey": "r12", "cells": {"c1": {"value": "Total des fonds de la sélection", "bindingId": None},
                                              "c2": {"value": "", "bindingId": None}, "c3": {"value": 9.9, "bindingId": None}}})
    # importé : 12 lignes en 9 pt, sans hauteur de ligne, cadre de 160 pt (besoin avec marges : 202 pt), une fusion, une cellule reliée
    imp = _el("el-imp", "table", (0.04, 0.05, 0.45, 160 / 540), {"columns": colonnes, "rows": lignes,
              "merges": [{"rowKey": "r12", "columnKey": "c1", "rowSpan": 1, "colSpan": 2}]},
              style(9), [_b(f"b{i}", "cell", f"L{i} c2", LIEE if i == 1 else None) for i in range(1, 12)])
    imp["detection"] = {"detected": True, "origin": "pptx-import"}
    ver = _el("el-ver", "table", (0.55, 0.05, 0.4, round(NATUREL(11) * 4 / 540, 4)), {"columns": colonnes, "rows": [
        {"rowKey": f"r{i}", "cells": {"c1": {"value": f"ZZ {i}", "bindingId": None}, "c2": {"value": i, "bindingId": f"v{i}"}, "c3": {"value": "", "bindingId": None}}}
        for i in (1, 2, 3)]}, style(11), [_b(f"v{i}", "cell", f"V{i}", LIEE if i == 2 else None) for i in (1, 2, 3)])
    ver["locked"] = True
    return [imp, ver]


@pytest.fixture
def integrite(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER, elements_integrite())
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector("[data-dm-element-id='el-ver'] table")
    yield page, pid
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def test_importe_fusion_verrouille_rechargement_valeurs_et_liaisons(integrite):
    page, pid = integrite
    imp0, ver0 = el_serveur(page, pid, "el-imp"), el_serveur(page, pid, "el-ver")
    m = mesure(page, "el-imp")                            # avant TASK 10 : tableau de 202 pt coupé par son cadre de 160 pt
    assert m["masquees"] == 0 and m["table"] <= m["el"] + 1.5 and not m["signale"] and m["marge"] < 2 * m["scale"], m
    assert cellule(page, "el-imp", "r12", "c1").get_attribute("colspan") == "2"
    cellule(page, "el-ver", "r1", "c1").click()
    taille(page, "28")                                    # verrouillé : cadre inchangé
    mv = mesure(page, "el-ver")
    # P8-10 (8 - PHASE 8.md, N°10) : au lieu de déborder (avant : débordement signalé), le contenu s'adapte au cadre
    # verrouillé — polices réduites à l'affichage seulement (28 pt reste enregistré), rien de masqué
    assert abs(mv["el"] - NATUREL(11) * 4 * mv["scale"]) < 1 and mv["masquees"] == 0 and not mv["signale"], mv
    assert "Police réduite" in (noeud(page, "el-ver").locator(".dm-workspace-el__body").first.get_attribute("title") or "")
    cellule(page, "el-ver", "r3", "c1").click()
    onglet(page, "Disposition")
    hauteur = page.locator(f"{RUBAN} input[aria-label='Hauteur (pt)']")
    hauteur.fill("40")
    hauteur.press("Enter")                                # avant TASK 10 : le cadre verrouillé grandissait
    enregistrer(page)
    ver1 = el_serveur(page, pid, "el-ver")
    assert ver1["layout"] == ver0["layout"] and ver1["style"]["rowStyles"] == {**ver0["style"]["rowStyles"], "r3": {"heightPt": 40}}
    assert ver1["style"]["cellStyles"]["r1"]["c1"]["fontSizePt"] == 28
    annuler(page)
    annuler(page)
    enregistrer(page)
    assert el_serveur(page, pid, "el-ver") == ver0        # Annuler rend le tableau exact
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-ver'] table")
    assert el_serveur(page, pid, "el-imp") == imp0, "le compactage d'affichage n'écrit rien"
    assert el_serveur(page, pid, "el-ver") == ver0
    m2, mv2 = mesure(page, "el-imp"), mesure(page, "el-ver")
    assert m2["masquees"] == 0 and abs(m2["el"] - m["el"]) < 0.5 and mv2["masquees"] == 0 and not mv2["signale"], (m2, mv2)
    for avant, eid in ((imp0, "el-imp"), (ver0, "el-ver")):
        apres = el_serveur(page, pid, eid)
        assert valeurs_et_liaisons(apres) == valeurs_et_liaisons(avant) and apres["bindings"] == avant["bindings"]
        assert apres["elementId"] == avant["elementId"] and apres["content"] == avant["content"]
