"""P11-17 (V162) — tableau relié à Excel (import synthétique, aucun fichier réel) : un texte saisi dans une cellule numérique bascule cette cellule
en Texte, la liaison Excel (excelLink : clés, en-tête, ordre source) et les autres cellules ne bougent pas ; une valeur numérique compatible
garde le format ; Annuler / Rétablir, enregistrement et F5 conservent l'état."""
import json

from test_p10_d3_d4_d5_excel_workspace import classeur, env, importer, page, tab  # noqa: F401
from test_task07_avance import td  # noqa: F401
from test_personnalisation import annuler
from test_tableaux_dimensions_bordures import enregistrer

TEXTE = {"kind": "text", "decimals": 0, "currency": None}


def cellule_el(p, eid, libelle, col="c2"):
    t = tab(p, eid)
    rk = next(k for l, k in t["excelLink"]["keys"]["rows"] if l == libelle)
    return rk, next(r for r in t["content"]["rows"] if r["rowKey"] == rk)["cells"][col]


def node(page, eid, rk, col):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{rk}'][data-dm-col='{col}']")


def saisir(page, eid, rk, col, texte):
    node(page, eid, rk, col).click()
    page.keyboard.press("F2")
    page.wait_for_function("() => document.activeElement && document.activeElement.isContentEditable")
    page.keyboard.press("Control+a")
    page.keyboard.type(texte)
    page.keyboard.press("Enter")


def test_tableau_excel_texte_en_cellule_numerique(page, env):  # noqa: F811
    classeur(env["racine"] / "p11_17.xlsx", [("MSCI World", 1.5), ("CAC 40", 2.5), ("Nasdaq", 3.5)])
    pid, eid = importer(page, env, "p11_17.xlsx", "Indices P11-17")
    p0 = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    lien0 = json.dumps(tab(p0, eid)["excelLink"], sort_keys=True)
    rk1, c1 = cellule_el(p0, eid, "MSCI World"); rk2, c2 = cellule_el(p0, eid, "CAC 40")
    assert isinstance(c1["value"], (int, float)) and isinstance(c2["value"], (int, float))      # colonne numérique (Perf)
    saisir(page, eid, rk1, "c2", "en attente")                                                 # texte → Texte, sans message d'erreur
    saisir(page, eid, rk2, "c2", "7,25")                                                       # nombre compatible : valeur brute 7.25
    assert not [t for t in page.locator(".dm-workspace-toast__msg").all_inner_texts() if "attendu" in t or "refus" in t.lower()]
    enregistrer(page)
    p1 = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    t1 = tab(p1, eid)
    assert cellule_el(p1, eid, "MSCI World")[1]["value"] == "en attente"
    assert t1["style"]["cellStyles"][rk1]["c2"]["format"] == TEXTE
    assert cellule_el(p1, eid, "CAC 40")[1]["value"] == 7.25 and not ((t1["style"].get("cellStyles") or {}).get(rk2) or {}).get("c2", {}).get("format")
    assert cellule_el(p1, eid, "Nasdaq")[1] == cellule_el(p0, eid, "Nasdaq")[1]                  # voisine intacte
    assert json.dumps(t1["excelLink"], sort_keys=True) == lien0                                # liaison Excel strictement inchangée
    annuler(page); annuler(page)                                   # deux saisies : on revient à l'état initial
    enregistrer(page)
    p2 = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    assert cellule_el(p2, eid, "MSCI World")[1]["value"] == c1["value"] and not ((tab(p2, eid)["style"].get("cellStyles") or {}).get(rk1) or {}).get("c2", {}).get("format")
    annuler(page, "Control+y"); annuler(page, "Control+y")
    enregistrer(page)
    page.reload(); page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{eid}'] td")
    p3 = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    assert cellule_el(p3, eid, "MSCI World")[1]["value"] == "en attente" and cellule_el(p3, eid, "CAC 40")[1]["value"] == 7.25
    assert tab(p3, eid)["style"]["cellStyles"][rk1]["c2"]["format"] == TEXTE and json.dumps(tab(p3, eid)["excelLink"], sort_keys=True) == lien0
