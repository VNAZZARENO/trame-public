"""P11-10 — mise en forme conditionnelle : tests UNITAIRES déterministes du moteur (port Python strict) + export PPTX.

La parité avec le moteur JavaScript (static/js/atelier/conditional-format.js) est vérifiée sur les MÊMES vecteurs par
test_p11_10_workspace.py › test_parite_moteur_js (résultats JSON identiques). Données exclusivement synthétiques.
"""
from __future__ import annotations

import copy
import io
import json
import math

import pytest

from trame import mise_en_forme_conditionnelle as M


# --- constructeurs -------------------------------------------------------------------------------------------
def tableau(colonnes, lignes, formats=None, regles=None, bindings=None, entetes=None):
    """colonnes : [ck] ; lignes : [(rk, {ck: valeur | dict cellule})] ; formats : {ck: format}."""
    cs = {ck: {"align": "right", "widthRatio": None, "format": (formats or {}).get(ck, {"kind": "number", "decimals": 2})} for ck in colonnes}
    rows = []
    for rk, cells in lignes:
        rows.append({"rowKey": rk, "cells": {ck: (cells.get(ck) if isinstance(cells.get(ck), dict) else {"value": cells.get(ck), "bindingId": None}) for ck in colonnes}})
    el = {"elementId": "t1", "kind": "table", "content": {"columns": [{"columnKey": c, "header": c} for c in colonnes], "rows": rows},
          "style": {"columnStyles": cs, "conditionalRules": regles or []}, "bindings": bindings or []}
    if entetes:
        el["content"]["sort"] = {"headerRows": entetes}
    return el


def st(fill=None, color=None, bold=False):
    return {"fill": fill, "color": color, "bold": bold}


def sign(ck="v", rid="s1", bold=True):
    return {"id": rid, "type": "sign", "enabled": True, "columnKey": ck, "positive": "#167337", "negative": "#BC1D2B", "bold": bold}


def bars(ck="v", rid="b1"):
    return {"id": rid, "type": "bars", "enabled": True, "columnKey": ck, "positive": "#83CFA1", "negative": "#EE929A"}


def heat(ck="v", three=True, rid="h1"):
    return {"id": rid, "type": "heat", "enabled": True, "columnKey": ck, "three": three, "low": "#E99797", "mid": "#FFF4D7", "high": "#8BC99A"}


def seuil(op, a, b=None, ck="v", unit="plain", scope="cell", rid="t1", style=None):
    return {"id": rid, "type": "threshold", "enabled": True, "columnKey": ck, "op": op, "a": a, "b": b, "unit": unit, "scope": scope,
            "style": style or st("#F7BFC4")}


def rang(n, sens="top", ties=True, ck="v", scope="cell", rid="k1", style=None):
    return {"id": rid, "type": "rank", "enabled": True, "columnKey": ck, "dir": sens, "n": n, "ties": ties, "scope": scope, "style": style or st("#B8E3C4")}


def perm_ligne(rk, rid="p1", scope="row", ck=None, style=None):
    return {"id": rid, "type": "permanent", "enabled": True, "match": "row", "rowKey": rk, "scope": scope, "columnKey": ck, "style": style or st("#FF5151")}


def perm_texte(texte, ref="nom", rid="p2", scope="row", ck=None, style=None):
    return {"id": rid, "type": "permanent", "enabled": True, "match": "text", "text": texte, "refColumnKey": ref, "scope": scope, "columnKey": ck,
            "style": style or st("#E8AD29")}


def perm_serie(sid, ref="nom", rid="p3", scope="row", ck=None, style=None):
    return {"id": rid, "type": "permanent", "enabled": True, "match": "series", "seriesId": sid, "refColumnKey": ref, "scope": scope, "columnKey": ck,
            "style": style or st("#E8AD29")}


def colonne(vals, fmt=None, regles=None):
    return tableau(["v"], [(f"r{i + 1}", {"v": v}) for i, v in enumerate(vals)], {"v": fmt} if fmt else None, regles)


def cellule(res, rk, ck="v"):
    return res["cells"].get(rk, {}).get(ck, {})


def erreurs(regles):
    e = []
    M.valider(regles, e.append)
    return e


# --- vecteurs partagés avec le moteur JavaScript (parité) -------------------------------------------------------
FONDS = ["nom", "j5", "m1", "ytd"]
PCT = {"kind": "percent", "decimals": 2, "percentBasis": "fraction"}


def scenario_financier(regles):
    """§ 23 : Fonds A-D, pourcentages stockés en fraction (-1 % = -0,01), 4 séries DataLoader distinctes (identités stables)."""
    lignes = [("rA", {"nom": {"value": "Fonds A", "bindingId": "bA"}, "j5": -0.01, "m1": 0.02, "ytd": 0.07}),
              ("rB", {"nom": {"value": "Fonds B", "bindingId": "bB"}, "j5": 0.01, "m1": -0.02, "ytd": 0.04}),
              ("rC", {"nom": {"value": "Fonds C", "bindingId": "bC"}, "j5": 0.0, "m1": 0.03, "ytd": -0.03}),
              ("rD", {"nom": {"value": "Fonds D", "bindingId": "bD"}, "j5": -0.02, "m1": 0.0, "ytd": -0.05})]
    b = [{"bindingId": "b" + x, "role": "cell", "seriesId": f"fixture_fonds|ZZF0{x}|NAV", "universeId": "fixture_fonds", "label": "Fonds " + x,
          "dateRule": {"kind": "report"}} for x in "ABCD"]
    el = tableau(FONDS, lignes, {"nom": {"kind": "text"}, "j5": PCT, "m1": PCT, "ytd": PCT}, regles, b)
    return el


REGLES_FIN = [perm_serie("fixture_fonds|ZZF0A|NAV", rid="pA", style=st("#FF0000")), perm_serie("fixture_fonds|ZZF0C|NAV", rid="pC", style=st("#FFA500")),
              sign("j5", "s5"), bars("m1", "bm"), rang(2, "top", True, "ytd", rid="top", style=st(None, None, True)),
              rang(2, "bottom", True, "ytd", rid="bot", style=st(None, "#7A0000")), heat("ytd", True, "hy")]

VECTEURS = {
    "barres_mixtes": colonne([-10, -5, 0, 5, 10], regles=[bars()]),
    "barres_positives": colonne([1, 2, 4], regles=[bars()]),
    "barres_negatives": colonne([-1, -2, -4], regles=[bars()]),
    "barres_nulles": colonne([0, 0, None, "x"], regles=[bars()]),
    "signe": colonne([2, -3, 0, None, "", "texte", True, {"value": 5, "formula": {"expr": "=1/0", "state": "error", "error": "#DIV/0!"}, "bindingId": None}],
                     regles=[sign()]),
    "seuils": colonne([-5, -2, 0, 2, 5], fmt=PCT | {"percentBasis": "points"}, regles=[seuil("between", -2, 2, unit="pct")]),
    "classement": colonne([3, 7, 7, 1, None, -2], regles=[rang(2, "top", True), rang(1, "bottom", False, rid="k2", style=st(None, "#FF0000"))]),
    "echelle3": colonne([-10, 0, 5, 10], regles=[heat()]),
    "echelle2": colonne([1, 2, 3], regles=[heat(three=False)]),
    "financier": scenario_financier(copy.deepcopy(REGLES_FIN)),
}


def test_vecteurs_json_et_deterministes():
    for nom, el in VECTEURS.items():
        a, b = M.resoudre(el), M.resoudre(copy.deepcopy(el))
        assert a == b, nom
        json.dumps(a)   # sérialisable : comparé tel quel au moteur JavaScript


# --- valeurs ----------------------------------------------------------------------------------------------------
def test_valeurs_reelles_et_exclusions():
    res = M.resoudre(VECTEURS["signe"])
    assert cellule(res, "r1") == {"color": "#167337", "bold": True}
    assert cellule(res, "r2") == {"color": "#BC1D2B", "bold": True}
    for rk in ("r3", "r4", "r5", "r6", "r7", "r8"):   # zéro, null, vide, texte, booléen, erreur de formule
        assert cellule(res, rk) == {}, rk


def test_valeur_affichee_arrondie_n_influence_pas_le_signe():
    el = colonne([0.0004, -0.0004], fmt={"kind": "number", "decimals": 0}, regles=[sign()])   # affichés « 0 » et « -0 »
    res = M.resoudre(el)
    assert cellule(res, "r1")["color"] == "#167337" and cellule(res, "r2")["color"] == "#BC1D2B"


def test_non_finis_exclus():
    el = colonne([1, float("inf"), float("nan"), -1], regles=[bars()])
    res = M.resoudre(el)
    assert "r2" not in res["cells"] and "r3" not in res["cells"]
    assert cellule(res, "r1")["bar"]["width"] == 50 and cellule(res, "r4")["bar"]["width"] == 50


# --- barres -----------------------------------------------------------------------------------------------------
def test_barres_mixtes_exigence_21():
    res = M.resoudre(VECTEURS["barres_mixtes"])
    s = M.stats(VECTEURS["barres_mixtes"], "v")
    assert s["abs"] == 10 and s["pos"] and s["neg"]
    attendu = {"r1": (0, 50), "r2": (25, 25), "r4": (50, 25), "r5": (50, 50)}
    for rk, (gauche, largeur) in attendu.items():
        b = cellule(res, rk)["bar"]
        assert (b["left"], b["width"], b["zero"]) == (gauche, largeur, 50), rk
    assert cellule(res, "r3")["bar"] == {"left": 50, "width": 0, "color": None, "zero": 50}   # zéro : aucune barre, ligne du zéro seule
    assert cellule(res, "r1")["bar"]["color"] == "#EE929A" and cellule(res, "r5")["bar"]["color"] == "#83CFA1"


def test_barres_un_seul_signe_et_nulles():
    pos = M.resoudre(VECTEURS["barres_positives"])
    assert [(cellule(pos, r)["bar"]["left"], cellule(pos, r)["bar"]["width"], cellule(pos, r)["bar"]["zero"]) for r in ("r1", "r2", "r3")] == \
        [(0, 25, None), (0, 50, None), (0, 100, None)]
    neg = M.resoudre(VECTEURS["barres_negatives"])
    assert [(cellule(neg, r)["bar"]["left"], cellule(neg, r)["bar"]["width"]) for r in ("r1", "r2", "r3")] == [(75, 25), (50, 50), (0, 100)]
    assert M.resoudre(VECTEURS["barres_nulles"])["cells"] == {}   # M = 0 : aucune barre


# --- comparaisons -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("op,a,b,vrais", [("gt", 2, None, [5]), ("gte", 2, None, [2, 5]), ("lt", -2, None, [-5]), ("lte", -2, None, [-5, -2]),
                                          ("eq", 0, None, [0]), ("neq", 0, None, [-5, -2, 2, 5]), ("between", -2, 2, [-2, 0, 2])])
def test_operateurs_bornes_incluses(op, a, b, vrais):
    vals = [-5, -2, 0, 2, 5]
    res = M.resoudre(colonne(vals, regles=[seuil(op, a, b)]))
    assert [v for i, v in enumerate(vals) if cellule(res, f"r{i + 1}").get("fill")] == vrais


def test_unites_pourcentages_fraction_points_bps_et_devise():
    # 5 % stocké 0,05 (fraction), 5 (points), 500 bps : tous égaux au seuil « 5 % » ; un montant 5 EUR n'est PAS un pourcentage
    el = tableau(["f", "p", "b", "e"], [("r1", {"f": 0.05, "p": 5, "b": 500, "e": 5})],
                 {"f": PCT, "p": {"kind": "percent", "decimals": 2}, "b": {"kind": "bps", "decimals": 0}, "e": {"kind": "currency", "decimals": 2, "currency": "EUR"}},
                 [seuil("eq", 5, ck=c, unit="pct", rid="t" + c) for c in "fpbe"])
    res = M.resoudre(el)
    assert [bool(cellule(res, "r1", c).get("fill")) for c in "fpbe"] == [True, True, True, False]
    el2 = copy.deepcopy(el)
    el2["style"]["conditionalRules"] = [seuil("eq", 5, ck="e", unit="plain")]
    assert cellule(M.resoudre(el2), "r1", "e").get("fill")   # 5 EUR = seuil 5 dans l'unité de la colonne, sans ÷100


def test_seuils_invalides_refuses():
    assert any(".a :" in e for e in erreurs([seuil("gt", float("nan"))]))
    assert any(".a :" in e for e in erreurs([seuil("gt", float("inf"))]))
    assert any(".b :" in e for e in erreurs([seuil("between", 3, 1)]))
    assert any(".b :" in e for e in erreurs([seuil("between", 1, None)]))
    assert any(".unit" in e for e in erreurs([seuil("gt", 1, unit="eur")]))
    assert erreurs([seuil("between", 1, 1)]) == []


def test_egalite_tolerance_binaire_seulement():
    el = colonne([0.07], fmt=PCT, regles=[seuil("eq", 7, unit="pct")])   # 0,07 × 100 = 7,000000000000001
    assert cellule(M.resoudre(el), "r1").get("fill")
    el = colonne([0.0701], fmt=PCT, regles=[seuil("eq", 7, unit="pct")])   # 7,01 % ≠ 7 % (jamais d'arrondi d'affichage)
    assert not cellule(M.resoudre(el), "r1").get("fill")


# --- classement -------------------------------------------------------------------------------------------------
def test_top_bottom_ex_aequo_et_manquants():
    res = M.resoudre(VECTEURS["classement"])   # 3, 7, 7, 1, None, -2
    assert sorted(rk for rk in res["cells"] if cellule(res, rk).get("fill")) == ["r2", "r3"]   # top 2 : 7 et 7
    el = colonne([3, 7, 7, 1], regles=[rang(1, "top", True)])
    assert sorted(M.resoudre(el)["cells"]) == ["r2", "r3"]   # ex æquo au seuil inclus
    el = colonne([3, 7, 7, 1], regles=[rang(1, "top", False)])
    assert sorted(M.resoudre(el)["cells"]) == ["r2"]   # exclus : départage par clé de ligne (r2 < r3), pas par position
    assert cellule(res, "r6").get("color") == "#FF0000"   # bottom 1 = -2 ; None ignoré


def test_classement_independant_de_l_ordre_des_lignes():
    el = colonne([3, 7, 7, 1], regles=[rang(1, "top", False)])
    el2 = copy.deepcopy(el)
    el2["content"]["rows"].reverse()
    assert M.resoudre(el)["cells"] == M.resoudre(el2)["cells"]


def test_classement_n_trop_grand_constante_negatives_nulles():
    assert sorted(M.resoudre(colonne([1, 2], regles=[rang(5)]))["cells"]) == ["r1", "r2"]
    assert sorted(M.resoudre(colonne([4, 4, 4], regles=[rang(1, ties=True)]))["cells"]) == ["r1", "r2", "r3"]
    assert sorted(M.resoudre(colonne([4, 4, 4], regles=[rang(1, ties=False)]))["cells"]) == ["r1"]
    assert sorted(M.resoudre(colonne([-3, 0, -1], regles=[rang(2, "bottom")]))["cells"]) == ["r1", "r3"]


# --- échelles ---------------------------------------------------------------------------------------------------
def test_echelles_min_centre_max_et_constantes():
    res = M.resoudre(VECTEURS["echelle3"])   # -10, 0, 5, 10 : centre = 0
    assert [cellule(res, r)["fill"] for r in ("r1", "r2", "r4")] == ["#E99797", "#FFF4D7", "#8BC99A"]
    assert cellule(res, "r3")["fill"] == M.melange("#FFF4D7", "#8BC99A", 0.5)
    res2 = M.resoudre(VECTEURS["echelle2"])
    assert [cellule(res2, r)["fill"] for r in ("r1", "r2", "r3")] == ["#E99797", M.melange("#E99797", "#8BC99A", 0.5), "#8BC99A"]
    assert cellule(M.resoudre(colonne([3, 3], regles=[heat()])), "r1")["fill"] == "#FFF4D7"
    assert cellule(M.resoudre(colonne([3, 3], regles=[heat(three=False)])), "r1")["fill"] == "#E99797"
    assert M.resoudre(colonne(["a", None], regles=[heat()]))["cells"] == {}
    res3 = M.resoudre(colonne([2, 4, 6], regles=[heat()]))   # un seul signe : centre = milieu min/max = 4
    assert cellule(res3, "r2")["fill"] == "#FFF4D7"


# --- mise en évidence permanente : identités ------------------------------------------------------------------
def test_identites_suivent_la_donnee():
    el = scenario_financier([perm_serie("fixture_fonds|ZZF0A|NAV", rid="pA", style=st("#FF0000")),
                             perm_ligne("rC", rid="pC", style=st("#FFA500"))])
    avant = M.resoudre(el)
    assert cellule(avant, "rA", "ytd")["fill"] == "#FF0000" and cellule(avant, "rC", "nom")["fill"] == "#FFA500"
    # permutation (tri), actualisation des valeurs, renommage : les couleurs suivent les identités
    el2 = copy.deepcopy(el)
    el2["content"]["rows"] = [el2["content"]["rows"][i] for i in (3, 2, 1, 0)]
    for r in el2["content"]["rows"]:
        r["cells"]["ytd"]["value"] = -r["cells"]["ytd"]["value"]
    el2["content"]["rows"][3]["cells"]["nom"]["value"] = "Fonds A (renommé)"
    el2["content"]["rows"][1]["cells"]["nom"]["value"] = "Fonds C (renommé)"
    apres = M.resoudre(el2)
    assert cellule(apres, "rA", "ytd")["fill"] == "#FF0000" and cellule(apres, "rC", "nom")["fill"] == "#FFA500"
    assert not cellule(apres, "rB", "nom").get("fill") and not cellule(apres, "rD", "nom").get("fill")
    # disparition : règle inactive, jamais transférée ; réapparition (même série, nouvelle ligne) : réactivée
    el3 = copy.deepcopy(el)
    el3["content"]["rows"] = [r for r in el3["content"]["rows"] if r["rowKey"] not in ("rA", "rC")]
    res3 = M.resoudre(el3)
    assert res3["status"] == {"pA": "missing-row", "pC": "missing-row"} and res3["cells"] == {}
    el4 = copy.deepcopy(el3)
    el4["content"]["rows"].append({"rowKey": "rZ", "cells": {"nom": {"value": "Fonds A", "bindingId": "bA"}, "j5": {"value": 0, "bindingId": None},
                                                             "m1": {"value": 0, "bindingId": None}, "ytd": {"value": 0, "bindingId": None}}})
    res4 = M.resoudre(el4)
    assert cellule(res4, "rZ", "ytd")["fill"] == "#FF0000" and res4["status"]["pA"] == "ok"


def test_portee_cellule_et_colonne_cible_modifiee():
    el = scenario_financier([perm_ligne("rB", scope="cell", ck="m1", style=st(None, "#0000FF", True))])
    res = M.resoudre(el)
    assert res["cells"] == {"rB": {"m1": {"color": "#0000FF", "bold": True}}}
    el["style"]["conditionalRules"][0]["columnKey"] = "ytd"
    assert M.resoudre(el)["cells"] == {"rB": {"ytd": {"color": "#0000FF", "bold": True}}}
    el["style"]["conditionalRules"][0]["columnKey"] = None   # colonne supprimée : inerte, jamais rattachée ailleurs
    res = M.resoudre(el)
    assert res["cells"] == {} and res["status"]["p1"] == "missing-column"


def test_doublons_textuels_et_identifiants_ambigus():
    el = tableau(["nom", "v"], [("r1", {"nom": "Alpha", "v": 1}), ("r2", {"nom": "Alpha", "v": 2}), ("r3", {"nom": "Beta", "v": 3})],
                 {"nom": {"kind": "text"}}, [perm_texte("Alpha")])
    assert sorted(M.resoudre(el)["cells"]) == ["r1", "r2"]   # correspondance textuelle exacte : tous les homonymes
    assert M.resoudre(tableau(["nom"], [("r1", {"nom": "alpha"})], None, [perm_texte("Alpha")]))["cells"] == {}   # exact (casse)
    b = [{"bindingId": "x1", "seriesId": "S", "role": "cell"}, {"bindingId": "x2", "seriesId": "S", "role": "cell"}]
    el = tableau(["nom"], [("r1", {"nom": {"value": "A", "bindingId": "x1"}}), ("r2", {"nom": {"value": "B", "bindingId": "x2"}})], None,
                 [perm_serie("S")], b)
    res = M.resoudre(el)
    assert res["cells"] == {} and res["status"]["p3"] == "ambiguous"   # identifiant censé unique : jamais appliqué au hasard


# --- priorités ---------------------------------------------------------------------------------------------------
def test_priorites_par_propriete_et_cumul():
    el = scenario_financier([perm_serie("fixture_fonds|ZZF0A|NAV", rid="pA", style=st("#FFA500")), sign("j5", "s5"), bars("j5", "b5"),
                             perm_ligne("rA", rid="p2", style=st("#00FF00", "#00FF00", False))])
    res = M.resoudre(el)
    c = cellule(res, "rA", "j5")   # fond orange (règle 1), texte rouge (règle 2 : -1 %), gras (règle 2), barre (règle 3) : cumul
    assert c["fill"] == "#FFA500" and c["color"] == "#BC1D2B" and c["bold"] is True and c["bar"]["color"] == "#EE929A"
    assert cellule(res, "rA", "nom") == {"fill": "#FFA500", "color": "#00FF00"}   # couleur de texte libre : règle 4
    regles = el["style"]["conditionalRules"]
    regles[0]["enabled"] = False   # désactivée : la règle suivante qui définit le fond l'emporte
    assert cellule(M.resoudre(el), "rA", "j5")["fill"] == "#00FF00"
    regles[0]["enabled"] = True
    regles[0], regles[3] = regles[3], regles[0]   # déplacement : la nouvelle première l'emporte
    assert cellule(M.resoudre(el), "rA", "j5")["fill"] == "#00FF00" and cellule(M.resoudre(el), "rA", "j5")["color"] == "#00FF00"
    el["style"]["conditionalRules"] = [r for r in regles if r["type"] != "permanent"]   # retrait : style de base (aucun fond)
    assert "fill" not in cellule(M.resoudre(el), "rA", "j5")


def test_style_non_coche_ne_retire_rien_et_en_tetes_exclus():
    el = tableau(["v"], [("h", {"v": "Perf"}), ("r1", {"v": 4}), ("r2", {"v": 2020})], None, [bars()], entetes=["h", "r2"])
    assert sorted(M.resoudre(el)["cells"]) == ["r1"]   # lignes d'en-tête déclarées exclues des règles de valeurs
    el = colonne([1], regles=[seuil("gt", 0, style=st(None, None, True))])
    assert cellule(M.resoudre(el), "r1") == {"bold": True}   # gras seul : ni fond ni couleur posés


def test_scenario_financier_reference_et_integrite():
    el = VECTEURS["financier"]
    avant = copy.deepcopy(el)
    res = M.resoudre(el)
    assert el == avant   # aucune mutation : valeurs, formules, styles d'origine intacts
    assert cellule(res, "rA", "nom")["fill"] == "#FF0000" and cellule(res, "rC", "nom")["fill"] == "#FFA500"
    assert cellule(res, "rA", "j5")["color"] == "#BC1D2B" and cellule(res, "rB", "j5")["color"] == "#167337" and "color" not in cellule(res, "rC", "j5")
    w = abs(-0.02 * 100) / (0.03 * 100) * 50   # -2 % / max absolu 3 % × 50 %, même calcul flottant que le moteur
    assert cellule(res, "rB", "m1")["bar"] == {"left": 50 - w, "width": w, "color": "#EE929A", "zero": 50}
    assert cellule(res, "rA", "ytd")["bold"] and cellule(res, "rB", "ytd")["bold"] and cellule(res, "rD", "ytd")["color"] == "#7A0000"
    assert cellule(res, "rA", "ytd")["fill"] == "#FF0000"   # priorité : mise en évidence permanente avant l'échelle de couleurs


# --- validation ----------------------------------------------------------------------------------------------
def test_validation_modele():
    assert erreurs(REGLES_FIN) == []
    assert erreurs(None) == [] and erreurs([]) == []
    assert any("type" in e for e in erreurs([{"id": "x", "type": "autre"}]))
    assert any("double" in e for e in erreurs([sign(rid="a"), bars(rid="a")]))
    assert any("clé inconnue" in e for e in erreurs([dict(sign(), extra=1)]))
    assert any("au moins une" in e for e in erreurs([seuil("gt", 1, style=st())]))
    assert any(".n :" in e for e in erreurs([rang(0)])) and any(".n :" in e for e in erreurs([rang(2.5)]))
    assert any("sans objet" in e for e in erreurs([dict(perm_ligne("r1"), text="x")]))
    assert any("obligatoire" in e for e in erreurs([{k: v for k, v in perm_texte("A").items() if k != "refColumnKey"}]))
    assert erreurs([dict(sign(), columnKey=None), dict(perm_ligne(None))]) == []   # clés supprimées tolérées (règles inertes)
    assert any("50 règles" in e for e in erreurs([sign(rid=f"s{i}") for i in range(51)]))


# --- export PowerPoint : tableau natif, dégradé à arrêts nets -----------------------------------------------------
def test_degrade_barre_xml():
    from lxml import etree
    from pptx.oxml.ns import qn
    from trame.export_tableaux import degrade_barre
    tc = etree.Element(qn("a:tcPr"))
    degrade_barre(tc, "#EDF0F3", {"left": 25.0, "width": 25.0, "color": "#EE929A", "zero": 50}, 100.0)
    stops = [(int(g.get("pos")), g[0].get("val")) for g in tc.iter(qn("a:gs"))]
    assert stops == [(0, "EDF0F3"), (25000, "EDF0F3"), (25000, "EE929A"), (49625, "EE929A"), (49625, "A2ACB9"), (50375, "A2ACB9"),
                     (50375, "EDF0F3"), (100000, "EDF0F3")]
    assert tc.find(qn("a:gradFill")).find(qn("a:lin")).get("ang") == "0"
    tc2 = etree.Element(qn("a:tcPr"))
    degrade_barre(tc2, None, {"left": 0, "width": 100.0, "color": "#83CFA1", "zero": None}, 80.0)
    assert [(int(g.get("pos")), g[0].get("val")) for g in tc2.iter(qn("a:gs"))] == [(0, "83CFA1"), (100000, "83CFA1")]
    tc3 = etree.Element(qn("a:tcPr"))
    degrade_barre(tc3, None, {"left": 0, "width": 40.0, "color": "#83CFA1", "zero": None}, 80.0)
    alphas = [g[0].find(qn("a:alpha")) for g in tc3.iter(qn("a:gs"))]
    assert [a is not None and a.get("val") == "0" for a in alphas] == [False, False, True, True]   # hors barre : transparent


def test_barre_exacte_scenario():
    el = VECTEURS["financier"]
    b = cellule(M.resoudre(el), "rB", "m1")["bar"]   # m1 = 2, -2, 3, 0 (%) : M = 3, -2 → 50 × 2/3
    assert math.isclose(b["width"], 50 * 2 / 3, abs_tol=1e-9) and math.isclose(b["left"], 50 - 50 * 2 / 3, abs_tol=1e-9)
    assert cellule(M.resoudre(el), "rD", "m1")["bar"]["width"] == 0   # 0 % : aucune barre, ligne du zéro seule
