"""Phase 3, TASK 17 — camemberts et anneaux importés restent des graphiques modifiables, sans perte de données.

Banc T05.25 (vrai dépôt /api/depots, rendu LibreOffice simulé, données synthétiques) ; deux contrôles ciblés :
1. Import : kind=chart, catégories et valeurs exactes, pourcentage du format des DONNÉES ×100 une seule fois (anneau
   sans format % : valeurs inchangées), couleurs, étiquettes, trou central dans le modèle et dans le dessin.
2. Édition : « Modifier les données » sur l'anneau, Annuler / Rétablir, enregistrement, rechargement ; identifiants,
   clés des parts, liaisons, styles et autres objets inchangés.
"""
import io
from decimal import Decimal

from pptx import Presentation

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, enregistrer, noeud
from test_task07_avance import modifier_donnees
from test_t05_25_camembert_importe import (ALLOCATION, COULEURS, NNBSP, THEMES, _pptx, el_serveur, etiquettes,  # noqa: F401
                                           page_import, projet_importe, serveur)


def arcs(page, eid):
    """Nombre d'arcs de chaque part dessinée : 1 pour un camembert, 2 (extérieur + trou) pour un anneau."""
    return noeud(page, eid).locator(".dm-workspace-chart__pie path").evaluate_all("ps => ps.map(p => (p.getAttribute('d').match(/A/g) || []).length)")


def test_import_camembert_et_anneau_en_graphiques_modifiables(page_import):
    page, pid, ids = page_import
    source = {s.name: s.chart for s in Presentation(io.BytesIO(_pptx())).slides[0].shapes}
    alloc, dev = el_serveur(page, pid, ids["Allocation"]), el_serveur(page, pid, ids["Devises"])
    assert (alloc["kind"], alloc["content"]["chartType"], dev["kind"], dev["content"]["chartType"]) == ("chart", "pie", "chart", "doughnut")
    # format 0.0 % des données : fractions ×100 une seule fois, exactement (aucun arrondi binaire)
    assert [(p["label"], p["value"]) for p in alloc["content"]["slices"]] == [(t, float(Decimal(str(v)) * 100)) for t, v in zip(THEMES, ALLOCATION)]
    assert alloc["style"]["dataLabels"]["format"]["kind"] == "percent" and alloc["style"]["dataLabels"]["content"] == "value"
    # anneau sans format % des données : valeurs brutes inchangées, le « 0 % » des étiquettes ne règle que l'affichage
    assert [(p["label"], p["value"]) for p in dev["content"]["slices"]] == [("EUR", 60), ("USD", 25), ("GBP", 10), ("JPY", 5)]
    assert dev["style"]["dataLabels"]["content"] == "categoryPercent"
    assert [s["color"] for s in alloc["style"]["sliceStyles"].values()] == ["#" + h for h in COULEURS]
    trou = int(source["Devises"].plots[0]._element.find("{*}holeSize").get("val")) / 100
    assert dev["style"]["pie"]["holeRatio"] == trou and alloc["style"]["pie"]["holeRatio"] == 0
    assert [b["bindingId"] for b in alloc["bindings"]] == [p["bindingId"] for p in alloc["content"]["slices"]]
    # dessin : graphiques SVG (pas d'image), trou central de l'anneau, étiquettes du fichier
    for nom in ("Allocation", "Devises"):
        assert noeud(page, ids[nom]).locator("img").count() == 0 and "dm-workspace-el--chart" in noeud(page, ids[nom]).get_attribute("class")
    assert arcs(page, ids["Allocation"]) == [1] * 5 and arcs(page, ids["Devises"]) == [2] * 4
    assert etiquettes(page, ids["Allocation"]) == [f"{v}{NNBSP}%" for v in ("23,0", "17,7", "35,9", "17,5", "4,4")]
    assert etiquettes(page, ids["Devises"]) == [f"{c} {v}{NNBSP}%" for c, v in (("EUR", 60), ("USD", 25), ("GBP", 10), ("JPY", 5))]


def test_modifier_les_donnees_annuler_retablir_enregistrer_recharger(page_import):
    page, pid, ids = page_import
    eid = ids["Devises"]
    avant = serveur(page, pid)
    dev0 = el_serveur(page, pid, eid)
    dlg = modifier_donnees(page, eid)
    assert dlg.locator("input[aria-label='Valeur de la part 1']").input_value() == "60"
    dlg.locator("input[aria-label='Valeur de la part 1']").fill("55,5")
    dlg.get_by_role("button", name="Appliquer").click()
    page.locator(".dm-cde").wait_for(state="detached")
    assert etiquettes(page, eid)[0] == f"EUR 58{NNBSP}%"                 # 55,5 / 95,5
    annuler(page)
    assert etiquettes(page, eid)[0] == f"EUR 60{NNBSP}%"
    annuler(page, "Control+y")
    assert etiquettes(page, eid)[0] == f"EUR 58{NNBSP}%"
    enregistrer(page)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] svg")
    assert etiquettes(page, eid)[0] == f"EUR 58{NNBSP}%" and arcs(page, eid) == [2] * 4
    dev = el_serveur(page, pid, eid)
    assert [p["value"] for p in dev["content"]["slices"]] == [55.5, 25, 10, 5]
    attendu = {**dev0, "content": {**dev0["content"], "slices": [{**dev0["content"]["slices"][0], "value": 55.5}] + dev0["content"]["slices"][1:]}}
    assert dev == attendu, "seule la valeur modifiée change : identifiants, clés, liaisons, styles, trou et géométrie intacts"
    apres = serveur(page, pid)
    autres = lambda p: [e for d in p["slides"] for e in d["elements"] if e["elementId"] != eid]
    assert autres(apres) == autres(avant), "camembert et courbe intacts"
