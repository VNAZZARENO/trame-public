"""TASK 07 (étape 5, Agent 2) — tableaux et graphiques avancés poc-2, dans la vraie application Trame (Edge).

Chaque fonctionnalité est vérifiée dans le rendu, dans le JSON enregistré sur le serveur, à l'annulation /
au rétablissement et après rechargement. Données entièrement synthétiques : valeurs d'exemple, séries
fictives « ZZ… XX » du faux DataLoader (test_panneau_donnees). Aucune donnée financière réelle.
"""
import copy
import json
import re

import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, champ, enregistrer, noeud, personnaliser
from aides_ruban import choisir_couleur

NNBSP = "\u202f"   # espace fine insécable du formateur commun (« 40 % »)
LIEE = {"seriesId": "fixture_taux|ZZTX10 XX|YIELD", "universeId": "fixture_taux"}   # série fictive du faux DataLoader


def _style_graphe(titre, series_styles):
    return {"title": titre, "showTitle": True, "showLegend": True, "legendPosition": "bottom", "fontFamily": "Calibri",
            "fontSizePt": 11, "background": None, "showGridlines": True,
            "axisX": {"show": True, "title": None, "format": {"kind": "date", "decimals": 0, "currency": None}},
            "axisY": {"show": True, "title": None, "min": None, "max": None, "format": {"kind": "number", "decimals": 1, "currency": None}},
            "seriesStyles": series_styles}


def _el(eid, kind, layout, content, style, bindings):
    return {"elementId": eid, "kind": kind, "name": eid, "description": None, "layout": dict(zip(("x", "y", "width", "height"), layout), rotation=0),
            "locked": False, "detection": {"detected": True, "origin": "user-inserted"}, "bindings": bindings, "content": content, "style": style}


def _b(bid, role, label, lien=None):
    return {"bindingId": bid, "role": role, "label": label, "seriesId": None, "universeId": None, **(lien or {})}


DATES = ["2026-04-30", "2026-05-31", "2026-06-30", "2026-07-31", "2026-08-31", "2026-09-30"]


def elements_de_test():
    tab = _el("el-tab", "table", (0.02, 0.03, 0.4, 0.3), {
        "columns": [{"columnKey": c, "header": h} for c, h in (("c1", "Fonds"), ("c2", "Perf."), ("c3", "Note"))],
        "rows": [{"rowKey": f"r{i + 1}", "cells": {c: {"value": v, "bindingId": f"b-r{i + 1}-{c}"} for c, v in zip(("c1", "c2", "c3"), vals)}}
                 for i, vals in enumerate([["ZZ Actions", 4.2, ""], ["ZZ Crédit", 1.1, ""], ["", "", ""]])]
    }, {"fontFamily": "Calibri", "fontSizePt": 11, "headerBackground": "#1D4274", "headerColor": "#FFFFFF", "bodyColor": "#101828",
        "borderColor": "#DFE4EA", "zebra": False, "showHeader": True,
        "columnStyles": {c: {"align": "left", "widthRatio": None, "format": {"kind": "text", "decimals": 0, "currency": None}} for c in ("c1", "c2", "c3")}},
        [_b(f"b-r{i + 1}-{c}", "cell", f"L{i + 1} {c}", LIEE if (i, c) == (0, "c2") else None) for i in range(3) for c in ("c1", "c2", "c3")])
    pie = _el("el-pie", "chart", (0.45, 0.03, 0.25, 0.4), {
        "chartType": "pie", "xKind": "category", "series": [],
        "slices": [{"sliceKey": f"p{i + 1}", "label": lab, "value": v, "bindingId": f"b-p{i + 1}"} for i, (lab, v) in enumerate([("Part A", 40), ("Part B", 35), ("Part C", 25)])]
    }, {**_style_graphe("Répartition", {}), "sliceStyles": {"p1": {"color": "#2A78D6"}, "p2": {"color": "#1BAF7A"}, "p3": {"color": "#EDA100"}},
        "pie": {"startAngleDeg": 0, "holeRatio": 0, "sort": "none"}}, [_b(f"b-p{i + 1}", "cell", f"Part {i + 1}") for i in range(3)])
    nuage = _el("el-nuage", "chart", (0.73, 0.03, 0.25, 0.4), {
        "chartType": "scatter", "xKind": "number",
        "series": [{"seriesKey": "s1", "label": "Nuage", "bindingId": "b-y", "xSource": {"bindingId": "b-x", "label": "Série X"},
                    "cachedPoints": [{"x": x, "y": y} for x, y in ((8.2, 2.1), (9.6, 3.4), (11.1, 2.8))]}]
    }, {**_style_graphe("Nuage", {"s1": {"color": "#2A78D6", "lineWidthPt": 2, "showMarkers": True, "markerSizePt": 6, "showLine": False}}),
        "axisX": {"show": True, "title": "X", "min": None, "max": None, "format": {"kind": "number", "decimals": 1, "currency": None}}},
        [_b("b-y", "series", "Série Y"), _b("b-x", "series", "Série X")])
    combi = _el("el-combi", "chart", (0.02, 0.5, 0.45, 0.45), {
        "chartType": "column", "xKind": "date",
        "series": [{"seriesKey": "s1", "label": "Encours", "bindingId": "b-s1", "cachedPoints": [{"x": d, "y": 10 + i} for i, d in enumerate(DATES)]},
                   {"seriesKey": "s2", "label": "Taux", "bindingId": "b-s2", "cachedPoints": [{"x": d, "y": 3 + i / 10} for i, d in enumerate(DATES)]}]
    }, {**_style_graphe("Combiné", {"s1": {"color": "#2A78D6", "lineWidthPt": 2, "showMarkers": False},
                                    "s2": {"color": "#1BAF7A", "lineWidthPt": 2, "showMarkers": True, "chartType": "line", "axis": "secondary"}}),
        "axisY2": {"show": True, "title": None, "min": None, "max": None, "format": {"kind": "percent", "decimals": 1, "currency": None}}},
        [_b("b-s1", "series", "Encours"), _b("b-s2", "series", "Taux")])
    courbe = _el("el-courbe", "chart", (0.52, 0.5, 0.45, 0.45), {
        "chartType": "line", "xKind": "date",
        "series": [{"seriesKey": "s1", "label": "Courbe", "bindingId": "b-c1", "cachedPoints": [{"x": d, "y": 1 + i} for i, d in enumerate(DATES)]}]
    }, _style_graphe("Courbe", {"s1": {"color": "#2A78D6", "lineWidthPt": 2, "showMarkers": False}}), [_b("b-c1", "series", "Courbe")])
    return [tab, pie, nuage, combi, courbe]


CREER = """async elements => {
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test TASK 07', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  p.slides[0].elements = elements;
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return p.projectId;
}"""


@pytest.fixture
def atelier(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER, elements_de_test())
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector("[data-dm-element-id='el-courbe']")
    yield page, pid
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def serveur(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def el_serveur(page, pid, eid):
    return next(e for d in serveur(page, pid)["slides"] for e in d["elements"] if e["elementId"] == eid)


def panneau(page):
    return page.locator(".dm-panel-customize")


def erreurs_panneau(page):
    return panneau(page).locator(".dm-panel-field__error:not([hidden])").all_inner_texts()


def td(page, row, col):
    return noeud(page, "el-tab").locator(f"td[data-dm-row='{row}'][data-dm-col='{col}']")


def valeurs_et_liaisons(e):
    """Ce qu'aucune mise en forme ne doit toucher : valeurs des cellules et liaisons reliées."""
    return ([[r["cells"][c]["value"] for c in sorted(r["cells"])] for r in e["content"]["rows"]],
            [b for b in e["bindings"] if b["seriesId"]])


def modifier_donnees(page, eid):
    noeud(page, eid).click()
    page.get_by_role("tab", name="Accueil").click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Modifier les données").click()
    page.locator(".dm-cde").wait_for()
    return page.locator(".dm-cde")


def relier(page, eid, rang, recherche, reporting="2026-01-15"):
    """Relie la liaison n° rang de l'élément à la série fictive cherchée, par la sidebar Données et son catalogue.

    Phase 5 : un TABLEAU passe par la sidebar V3 (cellule portant la rang-ième liaison, dans l'ordre de lecture ;
    règle « Dernière disponible » à la date du reporting `reporting`, posée si la présentation n'en a pas). « Remplacer »
    étant une demande explicite, la confirmation de remplacement est cochée si la sidebar la demande."""
    if noeud(page, eid).locator("table").count():
        relier_cellule(page, eid, noeud(page, eid).locator("td[data-dm-binding-id]").nth(rang), recherche, reporting, confirmer=True)
        return
    # P9-06 / P9-07 : un GRAPHIQUE passe par sa sidebar Données (carte n° rang dans l'ordre des liaisons : séries, série X
    # d'un nuage après sa série, parts) → Catalogue → Dates (période proposée) → Valider, remplacement confirmé si demandé.
    noeud(page, eid).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    page.locator(".dm-cdp .dm-cdp-choice").nth(rang).click()
    page.locator(".dm-cdp [data-act=link]").click()
    champ_recherche = page.locator(".dm-cdp [data-input=catalog-search]")
    champ_recherche.fill(recherche)
    champ_recherche.press("Enter")
    page.locator(".dm-cdp .dm-tdp-results tr[data-series]").first.click()
    page.locator(".dm-cdp .dm-tdp-foot [data-act=next]").click()
    page.wait_for_function("() => { const r = [...document.querySelectorAll('.dm-cdp .dm-tdp-date__res')]; return r.length && r.every(x => x.textContent && !x.textContent.startsWith('Lecture')); }")
    confirmer = page.locator(".dm-cdp [data-input=confirm-replace]")
    if confirmer.count():
        confirmer.check()
    page.locator(".dm-cdp [data-act=apply]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")


def relier_cellule(page, eid, td_cellule, recherche, reporting="2026-01-15", confirmer=False):
    """Phase 5 : relie une cellule de tableau par la sidebar V3 (Grille → Catalogue → Dates → Valider)."""
    cle = td_cellule.get_attribute("data-dm-row") + "|" + td_cellule.get_attribute("data-dm-col")
    noeud(page, eid).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    page.locator(f".dm-tdp-cell[data-cell='{cle}']").click()
    page.locator(".dm-tdp [data-act=link]").click()
    champ_recherche = page.locator(".dm-tdp [data-input=catalog-search]")
    champ_recherche.fill(recherche)
    champ_recherche.press("Enter")
    page.locator(".dm-tdp-results tr[data-series]").first.click()
    page.locator(".dm-tdp-foot [data-act=next]").click()
    page.wait_for_selector(".dm-tdp[data-step=dates]")
    date = page.locator(".dm-tdp [data-input=report-date]")
    if not date.input_value():
        date.fill(reporting)
        date.dispatch_event("change")
    page.locator(".dm-tdp [data-preset=latest]").click()
    if confirmer and page.locator(".dm-tdp [data-input=confirm-replace]").count():
        page.locator(".dm-tdp [data-input=confirm-replace]").check()
    page.wait_for_function("() => [...document.querySelectorAll('.dm-tdp-date__res')].every(x => x.textContent && !x.textContent.startsWith('Lecture'))")
    page.locator(".dm-tdp [data-act=apply]").click()
    try:
        page.wait_for_selector(".dm-tdp[data-step=grid]", timeout=5000)
    except Exception as exc:
        raise AssertionError(page.locator(".dm-tdp").inner_text()) from exc


# -- PHASE 1 : tableaux ---------------------------------------------------------------------------
# Lot « tableaux comme Excel » : les cellules se sélectionnent sur la slide et se mettent en forme par le ruban
# (l'ancienne grille du panneau Personnaliser a disparu). Mêmes vérifications qu'avant ce lot.

def ruban(page, onglet):
    page.get_by_role("tab", name=onglet, exact=True).click()
    return page.locator(".dm-workspace-ribbon")


def plage(page, debut, fin):
    """Clic sur la première cellule (row, col), Maj + clic sur la dernière."""
    td(page, *debut).click()
    td(page, *fin).click(modifiers=["Shift"])


def menu(page, libelle):
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=libelle, exact=True).click()


def dernier_toast(page):
    return page.locator(".dm-workspace-toast").last.inner_text()


def test_mise_en_forme_des_cellules_rendu_json_annulation_rechargement(atelier):
    page, pid = atelier
    avant = valeurs_et_liaisons(el_serveur(page, pid, "el-tab"))
    plage(page, ("r1", "c1"), ("r2", "c2"))
    assert "(4)" in page.locator(".dm-workspace-statusbar__sel").inner_text()
    r = ruban(page, "Accueil")
    choisir_couleur(page, "Remplissage", "#ffeeaa")                                   # palette intégrée (retour du 20/10)
    r.get_by_role("button", name="Gras", exact=True).click()
    r.get_by_role("button", name="Italique", exact=True).click()
    r.locator("select[aria-label='Taille (pt)']").select_option("14")
    r.get_by_role("button", name="Centrer", exact=True).click()
    r.get_by_role("button", name="Aligner en bas", exact=True).click()
    style = lambda: td(page, "r2", "c2").evaluate("n => [n.style.background, n.style.fontWeight, n.style.fontStyle, n.style.textAlign, n.style.verticalAlign, n.style.fontSize]")
    s = style()
    assert s[0] == "rgb(255, 238, 170)" and s[1:5] == ["700", "italic", "center", "bottom"] and "14px" in s[5]
    assert td(page, "r3", "c1").evaluate("n => n.style.background") == ""          # hors sélection
    # 6 opérations = 6 pas d'annulation
    for _ in range(6):
        annuler(page)
    assert style()[:2] == ["", ""] or style()[1] in ("", "400")
    for _ in range(6):
        annuler(page, "Control+y")
    assert style()[0] == "rgb(255, 238, 170)"
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["style"]["cellStyles"]["r2"]["c2"] == {"background": "#FFEEAA", "bold": True, "italic": True, "fontSizePt": 14, "align": "center", "verticalAlign": "bottom"}
    assert sorted(e["style"]["cellStyles"]) == ["r1", "r2"] and sorted(e["style"]["cellStyles"]["r1"]) == ["c1", "c2"]
    assert valeurs_et_liaisons(e) == avant                                           # aucune valeur, aucune liaison touchée
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert style()[0] == "rgb(255, 238, 170)"


def test_en_tete_lignes_et_bordures(atelier):
    page, pid = atelier
    td(page, "r1", "c1").click()
    r = ruban(page, "Création de tableau")
    r.get_by_role("button", name="En-tête en gras", exact=True).click()
    assert noeud(page, "el-tab").locator("th").first.evaluate("n => n.style.fontWeight") == "400"
    # bordures du tableau : cadre, quadrillage complet, tirets 1 pt
    r.get_by_role("button", name="Cadre", exact=True).click()
    r.locator("select[aria-label='Traits intérieurs']").select_option("all")
    r.locator("select[aria-label='Trait des bordures du tableau']").select_option("dashed")
    r.locator("select[aria-label='Épaisseur des bordures']").select_option("1")
    bords = td(page, "r1", "c1").evaluate("n => [n.style.borderLeft, n.style.borderRight, n.style.borderBottom]")
    assert all("dashed" in b for b in bords) and "1px" in bords[0]
    # cellule : bordure basse marine, épaisse ; ligne : hauteur
    td(page, "r2", "c3").click()
    r = ruban(page, "Accueil")
    r.get_by_role("button", name="Style des bordures", exact=True).click()
    menu(page, "Épaisseur : 3 pt")
    r.get_by_role("button", name="Style des bordures", exact=True).click()   # couleur du trait : même palette (Marine)
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=re.compile("^Couleur du trait")).click()
    page.locator(".dm-palette .dm-palette__sw[data-color='#1D4274']").first.click()
    r.get_by_role("button", name="Bordures", exact=True).click()
    menu(page, "Bordure inférieure")
    assert "rgb(29, 66, 116)" in td(page, "r2", "c3").evaluate("n => getComputedStyle(n).borderBottomColor")
    hauteur = ruban(page, "Disposition").locator("input[aria-label='Hauteur (pt)']")
    hauteur.fill("30")
    hauteur.press("Enter")
    assert "30px" in noeud(page, "el-tab").locator("tbody tr").nth(1).evaluate("n => n.style.height")
    enregistrer(page)
    st = el_serveur(page, pid, "el-tab")["style"]
    assert st["headerBold"] is False and st["border"] == {"widthPt": 1, "dash": "dashed", "inner": "all", "outer": True}
    assert st["cellStyles"]["r2"]["c3"]["borders"] == {"bottom": {"widthPt": 3, "dash": "solid", "color": "#1D4274"}}
    assert st["rowStyles"]["r2"] == {"heightPt": 30}
    # retour aux bordures d'origine : style.border retiré, rendu poc-1
    ruban(page, "Création de tableau").get_by_role("button", name="Bordures d'origine", exact=True).click()
    assert td(page, "r1", "c1").evaluate("n => n.style.borderLeft") == ""
    enregistrer(page)
    assert "border" not in el_serveur(page, pid, "el-tab")["style"]


def test_fusion_refus_motive_succes_defusion_et_liaisons(atelier):
    page, pid = atelier
    # la plage recouvre une cellule reliée (r1/c2) et des valeurs : refus, rien n'est modifié
    plage(page, ("r1", "c1"), ("r2", "c2"))
    ruban(page, "Disposition").get_by_role("button", name="Fusionner les cellules", exact=True).click()
    assert "reliée" in dernier_toast(page)
    assert td(page, "r1", "c1").get_attribute("colspan") is None
    # ligne 3 vide : fusion des 3 colonnes ; les 2 liaisons vides recouvertes sont retirées
    plage(page, ("r3", "c1"), ("r3", "c3"))
    ruban(page, "Disposition").get_by_role("button", name="Fusionner les cellules", exact=True).click()
    assert td(page, "r3", "c1").get_attribute("colspan") == "3" and td(page, "r3", "c2").count() == 0
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["content"]["merges"] == [{"rowKey": "r3", "columnKey": "c1", "rowSpan": 1, "colSpan": 3}]
    assert len(e["bindings"]) == 7 and e["content"]["rows"][2]["cells"]["c2"]["bindingId"] is None
    assert valeurs_et_liaisons(e)[1] == [b for b in elements_de_test()[0]["bindings"] if b["seriesId"]]
    # annulation : un seul pas ; rétablissement
    annuler(page)
    assert td(page, "r3", "c2").count() == 1
    annuler(page, "Control+y")
    assert td(page, "r3", "c2").count() == 0
    # défusion : les cellules libérées redeviennent reliables (nouvelles liaisons vides)
    td(page, "r3", "c1").click()                          # l'annulation a désélectionné le tableau
    ruban(page, "Disposition").get_by_role("button", name="Annuler la fusion", exact=True).click()
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["content"]["merges"] == [] and len(e["bindings"]) == 9
    assert all(e["content"]["rows"][2]["cells"][c]["bindingId"] for c in ("c1", "c2", "c3"))


def test_cellule_fusionnee_hors_de_la_navigation_au_clavier(atelier):
    page, pid = atelier
    plage(page, ("r3", "c1"), ("r3", "c3"))
    ruban(page, "Disposition").get_by_role("button", name="Fusionner les cellules", exact=True).click()
    # édition directe sur la slide (Agent 1) : Tab passe de r3/c1 (fusionnée) à la cellule suivante sans s'arrêter sur r3/c2
    td(page, "r3", "c1").dblclick()
    page.keyboard.type("Total")
    page.keyboard.press("Tab")
    edite = page.evaluate("() => { const a = document.activeElement; return a && a.closest('td') ? [a.closest('td').dataset.dmRow, a.closest('td').dataset.dmCol] : null; }")
    assert edite != ["r3", "c2"]
    page.keyboard.press("Escape")
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["content"]["rows"][2]["cells"]["c1"]["value"] == "Total"


# -- PHASE 2 : graphiques --------------------------------------------------------------------------

def test_insertion_des_nouveaux_types_par_le_ruban(atelier):
    page, pid = atelier
    # TASK 14 : le menu texte est remplacé par la galerie des graphiques (mêmes variantes, mêmes structures poc-2)
    for nom in ["Secteurs — Camembert", "Secteurs — Anneau", "Nuage X / Y", "Colonnes + courbe, 2 axes"]:
        page.get_by_role("tab", name="Insertion").click()
        page.locator(".dm-workspace-ribbon").get_by_role("button", name="Graphique").click()
        page.get_by_role("dialog", name="Insérer un graphique").get_by_role("button", name=nom, exact=True).click()
        page.keyboard.press("Escape")
    enregistrer(page)                                   # le serveur valide les 4 structures poc-2
    types = [e["content"].get("chartType") for e in serveur(page, pid)["slides"][0]["elements"]]
    assert types[-4:] == ["pie", "doughnut", "scatter", "column"]
    assert page.locator(".dm-workspace-slide .dm-workspace-chart__empty").count() == 0
    assert "affichage à venir" not in page.locator(".dm-workspace-slide").inner_text()


def test_camembert_parts_editeur_annulation_et_part_reliee(atelier):
    page, pid = atelier
    relier(page, "el-pie", 0, "ZZTX10 XX")               # part 1 reliée : dernière valeur de la série fictive
    dlg = modifier_donnees(page, "el-pie")
    valeur1 = dlg.locator("input[aria-label='Valeur de la part 1']")
    assert valeur1.is_disabled() and valeur1.input_value() == "12"
    assert dlg.locator(".dm-cde-lock").count() == 1
    dlg.get_by_role("button", name="Ajouter une part").click()
    dlg.locator("input[aria-label='Valeur de la part 4']").fill("-3")
    dlg.get_by_role("button", name="Appliquer").click()
    assert "positive" in dlg.locator(".dm-cde-msg").inner_text()     # refus motivé, boîte ouverte
    dlg.locator("input[aria-label='Valeur de la part 4']").fill("12,5")
    dlg.locator("input[aria-label='Nom de la part 4']").fill("Liquidités")
    dlg.get_by_role("button", name="Supprimer la part Part C").click()
    dlg.get_by_role("button", name="Appliquer").click()
    page.locator(".dm-cde").wait_for(state="detached")
    enregistrer(page)
    e = el_serveur(page, pid, "el-pie")
    assert [(p["label"], p["value"]) for p in e["content"]["slices"]] == [("Part A", 12.0), ("Part B", 35), ("Liquidités", 12.5)]
    assert sorted(e["style"]["sliceStyles"]) == ["p1", "p2", "p4"] and len(e["bindings"]) == 3
    assert next(b for b in e["bindings"] if b["bindingId"] == "b-p1")["seriesId"] == LIEE["seriesId"]
    legende = lambda: noeud(page, "el-pie").locator(".dm-workspace-chart__legend text").all_text_contents()
    assert legende() == ["Part A", "Part B", "Liquidités"]
    annuler(page)
    assert legende() == ["Part A", "Part B", "Part C"]
    annuler(page, "Control+y")
    assert legende() == ["Part A", "Part B", "Liquidités"]


def test_camembert_anneau_forme_et_etiquettes(atelier):
    page, pid = atelier
    personnaliser(page, "el-pie", "colors")
    champ(page, "content.chartType").locator("select").select_option("doughnut")
    trou = champ(page, "style.pie.holeRatio").locator("input")
    trou.fill("60")
    trou.press("Enter")
    angle = champ(page, "style.pie.startAngleDeg").locator("input")
    angle.fill("90")
    angle.press("Enter")
    champ(page, "style.pie.sort").locator("select").select_option("desc")
    # P10-08 : étiquettes réglées par le bouton Étiquettes du ruban (section de la sidebar retirée)
    from test_p10_08_etiquettes import menu_etiquettes
    m = menu_etiquettes(page, noeud(page, "el-pie"))
    m.get_by_label("Afficher les étiquettes", exact=True).click()
    m.get_by_label("Contenu", exact=True).select_option("categoryPercent")
    m.get_by_label("Position", exact=True).select_option("outsideEnd")
    page.keyboard.press("Escape")
    etiquettes = noeud(page, "el-pie").locator(".dm-workspace-chart__datalabel").all_text_contents()
    assert etiquettes == [f"Part A 40{NNBSP}%", f"Part B 35{NNBSP}%", f"Part C 25{NNBSP}%"]
    assert noeud(page, "el-pie").locator(".dm-workspace-chart__pie path").count() == 3
    enregistrer(page)
    e = el_serveur(page, pid, "el-pie")
    assert e["content"]["chartType"] == "doughnut" and e["style"]["pie"] == {"startAngleDeg": 90, "holeRatio": 0.6, "sort": "desc"}
    assert e["style"]["dataLabels"]["content"] == "categoryPercent" and e["style"]["dataLabels"]["position"] == "outsideEnd"
    # retour au camembert : le trou est remis à 0 dans la même modification
    panneau(page).locator("[data-dm-section=colors]").click()
    champ(page, "content.chartType").locator("select").select_option("pie")
    enregistrer(page)
    assert el_serveur(page, pid, "el-pie")["style"]["pie"]["holeRatio"] == 0


def test_nuage_editeur_options_et_liaisons_x_y(atelier):
    page, pid = atelier
    dlg = modifier_donnees(page, "el-nuage")
    dlg.locator("input[aria-label='X du point 2']").fill("abc")
    dlg.get_by_role("button", name="Appliquer").click()
    assert "numériques" in dlg.locator(".dm-cde-msg").inner_text()
    dlg.locator("input[aria-label='X du point 2']").fill("10,4")
    dlg.get_by_role("button", name="Ajouter un point").click()
    dlg.locator("input[aria-label='X du point 4']").fill("13")
    dlg.locator("input[aria-label='Y du point 4']").fill("-1,5")
    dlg.locator("input[aria-label='Date du point 4']").fill("2026-09-30")
    dlg.get_by_role("button", name="Appliquer").click()
    page.locator(".dm-cde").wait_for(state="detached")
    assert noeud(page, "el-nuage").locator("svg > circle").count() == 4   # points, hors pastille de légende
    personnaliser(page, "el-nuage", "colors")
    champ(page, "style.seriesStyles.s1.showLine").locator("input").check()
    taille = champ(page, "style.seriesStyles.s1.markerSizePt").locator("input")
    taille.fill("9")
    taille.press("Enter")
    assert noeud(page, "el-nuage").locator("path[stroke='#2A78D6']").count() == 1
    # P10-11 : les limites de l'axe X du nuage se règlent désormais dans le menu Axes du ruban (même opération setAxisXBound)
    page.get_by_role("tab", name="Création de graphique", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Axes", exact=True).click()
    menu = page.locator(".dm-workspace-menu--axes:not([inert])")
    menu.locator("[data-dm-ax=x-max-auto]").uncheck()
    menu.locator("[data-dm-ax=x-max]").fill("5")
    menu.locator("[data-dm-ax=x-max]").press("Tab")
    menu.locator("[data-dm-ax=x-min-auto]").uncheck()
    menu.locator("[data-dm-ax=x-min]").fill("8")
    menu.locator("[data-dm-ax=x-min]").press("Tab")
    assert any("inférieur" in t for t in page.locator(".dm-workspace-toast").all_inner_texts())   # min ≥ max : refusé
    menu.locator("[data-dm-ax=x-max]").fill("20")
    menu.locator("[data-dm-ax=x-max]").press("Tab")
    page.keyboard.press("Escape")
    page.wait_for_selector(".dm-workspace-menu--axes:not([inert])", state="detached")
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url):   # bouton Enregistrer (focus rendu au ruban)
        page.locator("[data-ref=btnSave]").click()
    page.get_by_role("tab", name="Accueil", exact=True).click()   # retour à l'onglet des liaisons (le test d'origine y était déjà)
    e = el_serveur(page, pid, "el-nuage")
    assert e["content"]["series"][0]["cachedPoints"][1] == {"x": 10.4, "y": 3.4}
    assert e["content"]["series"][0]["cachedPoints"][3] == {"x": 13, "y": -1.5, "date": "2026-09-30"}
    assert e["style"]["seriesStyles"]["s1"]["showLine"] is True and e["style"]["seriesStyles"]["s1"]["markerSizePt"] == 9
    assert e["style"]["axisX"]["max"] == 20
    # liaisons : Y puis X ; les points sont calculés sur les dates communes des deux séries fictives
    relier(page, "el-nuage", 0, "ZZAP XX")
    relier(page, "el-nuage", 1, "ZZTX10 XX")
    enregistrer(page)
    pts = el_serveur(page, pid, "el-nuage")["content"]["series"][0]["cachedPoints"]
    # P9-07 : la période enregistrée remplace l'ancien « autant de points qu'avant » (arbitrage du 12/11) : points sans
    # date d'origine → 1 an par défaut, fin proposée = dernière observation (pas de date du reporting) ; chaque point garde la
    # valeur X ET la valeur Y observées à la MÊME date (aucun décalage). Attendu calculé depuis les séries fictives (rampe
    # mensuelle 2025-MM-28, valeur = mois) restreintes à la période [28/12/2024 ; 28/12/2025].
    fictif = {f"2025-{m:02d}-28": float(m) for m in range(1, 13)}
    attendu = [{"x": fictif[d], "y": fictif[d], "date": d} for d in sorted(fictif) if "2024-12-28" <= d <= "2025-12-28"]
    assert pts == attendu
    liens = {b["bindingId"]: b for b in el_serveur(page, pid, "el-nuage")["bindings"]}
    s1 = el_serveur(page, pid, "el-nuage")["content"]["series"][0]
    assert liens[s1["bindingId"]]["dateRule"] == liens[s1["xSource"]["bindingId"]]["dateRule"] == {"kind": "offset", "n": 1, "unit": "years", "reference": "2025-12-28"}
    dlg = modifier_donnees(page, "el-nuage")
    assert dlg.locator("input[aria-label='X du point 1']").is_disabled() and dlg.get_by_role("button", name="Ajouter un point").is_disabled()
    dlg.get_by_role("button", name="Annuler").click()


def test_combine_axe_secondaire_type_par_serie_et_etiquettes(atelier):
    page, pid = atelier
    personnaliser(page, "el-combi", "colors")
    champ(page, "style.seriesStyles.s1.axis").locator("button[data-value='secondary']").click()
    assert any("axe principal" in m for m in erreurs_panneau(page))
    champ(page, "style.seriesStyles.s2.chartType").locator("select").select_option("area")
    assert noeud(page, "el-combi").locator("path[fill-opacity='0.16']").count() == 1     # aire dessinée
    assert noeud(page, "el-combi").locator(".dm-workspace-chart__label--y2").count() > 0  # graduations de l'axe secondaire
    panneau(page).locator("[data-dm-section=axes]").click()
    assert panneau(page).locator("[data-dm-op='remove-y2']").is_disabled()             # encore utilisé par s2
    titre = champ(page, "style.axisY2.title").locator("input")
    titre.fill("Taux (%)")
    titre.press("Enter")
    assert "Taux (%)" in noeud(page, "el-combi").locator(".dm-workspace-chart__axis-title").all_text_contents()
    # P10-08 : étiquettes réglées par le bouton Étiquettes du ruban (section de la sidebar retirée)
    from test_p10_08_etiquettes import menu_etiquettes
    m = menu_etiquettes(page, noeud(page, "el-combi"))
    m.get_by_label("Afficher les étiquettes", exact=True).click()
    m.get_by_label("Dernier point seulement", exact=True).click()
    m.locator("select[aria-label$=' : étiquettes']").nth(0).select_option("false")
    page.keyboard.press("Escape")
    assert noeud(page, "el-combi").locator(".dm-workspace-chart__datalabel").all_text_contents() == [f"3,5{NNBSP}%"]
    # s2 revient sur l'axe principal : l'axe secondaire peut alors être supprimé
    panneau(page).locator("[data-dm-section=colors]").click()
    champ(page, "style.seriesStyles.s2.axis").locator("button[data-value='primary']").click()
    panneau(page).locator("[data-dm-section=axes]").click()
    panneau(page).locator("[data-dm-op='remove-y2']").click()
    assert noeud(page, "el-combi").locator(".dm-workspace-chart__label--y2").count() == 0
    enregistrer(page)
    st = el_serveur(page, pid, "el-combi")["style"]
    assert "axisY2" not in st and st["seriesStyles"]["s2"]["chartType"] == "area" and "axis" not in st["seriesStyles"]["s2"]
    assert st["dataLabels"]["lastPointOnly"] is True and st["seriesStyles"]["s1"]["dataLabels"] == {"show": False}


def test_types_existants_conversions_et_refus_motives(atelier):
    page, pid = atelier
    personnaliser(page, "el-courbe", "colors")
    champ(page, "content.chartType").locator("select").select_option("column")
    assert noeud(page, "el-courbe").locator("svg > rect[rx]").count() == 6   # colonnes, hors légende
    personnaliser(page, "el-combi", "colors")
    champ(page, "content.chartType").locator("select").select_option("bar")
    assert any("Barres horizontales" in m or "barres horizontales" in m for m in erreurs_panneau(page))
    enregistrer(page)
    assert el_serveur(page, pid, "el-courbe")["content"]["chartType"] == "column"
    assert el_serveur(page, pid, "el-combi")["content"]["chartType"] == "column"


def test_duplication_des_nouveaux_types_valide(atelier):
    page, pid = atelier
    plage(page, ("r3", "c1"), ("r3", "c2"))
    ruban(page, "Disposition").get_by_role("button", name="Fusionner les cellules", exact=True).click()
    for eid in ("el-pie", "el-nuage", "el-tab", "el-combi"):
        noeud(page, eid).click()
        page.keyboard.press("Control+d")
    enregistrer(page)                                        # le serveur valide les copies (liaisons renommées)
    els = serveur(page, pid)["slides"][0]["elements"]
    assert len(els) == 9
    origines = {e["elementId"] for e in elements_de_test()}
    copies = [e for e in els if e["elementId"] not in origines]   # une copie se place juste après son original
    assert sorted(str(c["content"].get("chartType")) for c in copies) == ["None", "column", "pie", "scatter"]
    nuage = next(c for c in copies if c["content"].get("chartType") == "scatter")
    assert nuage["content"]["series"][0]["xSource"]["bindingId"] == nuage["bindings"][1]["bindingId"] != "b-x"
    assert next(c for c in copies if c["kind"] == "table")["content"]["merges"] == [{"rowKey": "r3", "columnKey": "c1", "rowSpan": 1, "colSpan": 2}]


def test_graphiques_existants_rendu_inchange(atelier):
    """Les types poc-1 gardent leur rendu (comparaison complète faite hors pytest sur 1 608 éléments réels)."""
    page, pid = atelier
    assert noeud(page, "el-courbe").locator("path[stroke='#2A78D6']").count() == 1
    assert noeud(page, "el-courbe").locator(".dm-workspace-chart__datalabel").count() == 0
    assert noeud(page, "el-courbe").locator(".dm-workspace-chart__axis-title").count() == 0
