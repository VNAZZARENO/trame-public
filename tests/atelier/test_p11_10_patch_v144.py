"""P11-10 PATCH V144 — D1 (comparaisons numériques), D2 (ex æquo), D3 (unités incompatibles), D4 (parité des validateurs).

Tests UNITAIRES du moteur Python ; le moteur JavaScript est confronté aux MÊMES vecteurs et au MÊME corpus de validation
par test_p11_10_patch_v144_workspace.py (résultats JSON et verdicts identiques). Données exclusivement synthétiques.
"""
from __future__ import annotations

import copy
import json

import pytest

from trame import mise_en_forme_conditionnelle as M
from test_p11_10_mise_en_forme_conditionnelle import (REGLES_FIN, bars, cellule, colonne, erreurs, heat, perm_ligne, perm_serie, perm_texte,
                                                      rang, seuil, sign, st, tableau)

PCT_F = {"kind": "percent", "decimals": 2, "percentBasis": "fraction"}
PCT_P = {"kind": "percent", "decimals": 2}
BPS = {"kind": "bps", "decimals": 0}
EUR = {"kind": "currency", "decimals": 2, "currency": "EUR"}
USD = {"kind": "currency", "decimals": 2, "currency": "USD"}
NUM = {"kind": "number", "decimals": 2}


def cellules_formats(vals_fmts, regles):
    """Une colonne « v » : chaque cellule porte son propre format (cellStyles), comme une colonne aux formats mélangés."""
    el = tableau(["v"], [(f"r{i + 1}", {"v": v}) for i, (v, _) in enumerate(vals_fmts)], None, regles)
    el["style"]["cellStyles"] = {f"r{i + 1}": {"v": {"format": f}} for i, (_, f) in enumerate(vals_fmts)}
    return el


def selection(res):
    return sorted(rk for rk, cs in res["cells"].items() if cs.get("v", {}).get("fill") or cs.get("v", {}).get("bar") or cs.get("v", {}).get("color"))


# --- vecteurs partagés avec le moteur JavaScript ---------------------------------------------------------------
VECTEURS_V144 = {
    "d1_milliard": colonne([1_000_000_000.5, 1_000_000_000], regles=[seuil("gt", 1_000_000_000)]),
    "d1_proche_zero": colonne([1e-10, -1e-10, 0], regles=[seuil("gt", 0), seuil("lt", 0, rid="t2", style=st(None, "#FF0000"))]),
    "d1_formule_binaire": colonne([0.1 + 0.2, 0.3], regles=[seuil("eq", 0.3)]),
    "d1_operateurs_pct": cellules_formats([(0.07, PCT_F), (7, PCT_P), (700, BPS), (0.0701, PCT_F)],
                                          [seuil(op, 7, 7 if op == "between" else None, unit="pct", rid="t" + op, style=st(f"#00000{i}"))
                                           for i, op in enumerate(("gt", "gte", "lt", "lte", "eq", "neq", "between"))]),
    "d2_top1": cellules_formats([(0.07, PCT_F), (7, PCT_P), (0.05, PCT_F)], [rang(1, "top", True)]),
    "d2_bottom1": cellules_formats([(0.07, PCT_F), (7, PCT_P), (0.09, PCT_F)], [rang(1, "bottom", True)]),
    "d2_sans_ex_aequo": cellules_formats([(7, PCT_P), (0.07, PCT_F), (700, BPS)], [rang(1, "top", False)]),
    "d2_constante_echelle": cellules_formats([(0.07, PCT_F), (7, PCT_P), (700, BPS)], [heat(three=False)]),
    "d3_eur_pct": cellules_formats([(0.05, PCT_F), (100, EUR)], [rang(1, "top", True), bars(rid="b2"), heat(rid="h2")]),
    "d3_eur_usd": cellules_formats([(100, EUR), (90, USD)], [rang(1, "top", True)]),
    "d3_num_pct": cellules_formats([(3, NUM), (0.05, PCT_F)], [bars()]),
    "d3_pct_compatibles": cellules_formats([(0.05, PCT_F), (3, PCT_P), (100, BPS), ("texte", NUM), (None, EUR)], [rang(1, "top", True), bars(rid="b2")]),
    "d3_eur_homogene": cellules_formats([(100, EUR), (250, EUR), (-50, EUR)], [bars(), rang(1, rid="k2")]),
}


def test_d1_reproductions_contre_audit():
    res = M.resoudre(VECTEURS_V144["d1_milliard"])
    assert cellule(res, "r1").get("fill") and not cellule(res, "r2")          # 1 000 000 000,50 > 1 000 000 000
    res = M.resoudre(VECTEURS_V144["d1_proche_zero"])
    assert cellule(res, "r1").get("fill") and cellule(res, "r2").get("color") == "#FF0000" and not cellule(res, "r3")


def test_d1_artefacts_binaires_et_conversions_exacts():
    # 0,1 + 0,2 = 0,30000000000000004 : écart de représentation (17 chiffres significatifs, au-delà des 15 garantis par un double)
    res = M.resoudre(VECTEURS_V144["d1_formule_binaire"])
    assert cellule(res, "r1").get("fill") and cellule(res, "r2").get("fill")
    assert M.normaliser(0.07, 2) == 7 and M.normaliser(700, -2) == 7 and M.normaliser(0.0701, 2) == 7.01
    assert M.normaliser(1_000_000_000.5, 0) == 1_000_000_000.5 and M.normaliser(1e-10, 0) == 1e-10
    assert M.normaliser(-1e-10, 0) == -1e-10 and M.normaliser(-0.0, 0) == 0 and M.normaliser(123456789012345678, 0) == 123456789012346000


def test_d1_sept_operateurs_bornes_et_unites():
    res = M.resoudre(VECTEURS_V144["d1_operateurs_pct"])   # 7 % fraction, 7 % points, 700 bps, 7,01 % fraction
    attendus = {"gt": ["r4"], "gte": ["r1", "r2", "r3", "r4"], "lt": [], "lte": ["r1", "r2", "r3"], "eq": ["r1", "r2", "r3"],
                "neq": ["r4"], "between": ["r1", "r2", "r3"]}
    regles = VECTEURS_V144["d1_operateurs_pct"]["style"]["conditionalRules"]
    for r in regles:   # chaque opérateur évalué seul (la priorité par propriété masquerait les suivants)
        el = copy.deepcopy(VECTEURS_V144["d1_operateurs_pct"])
        el["style"]["conditionalRules"] = [r]
        got = sorted(rk for rk, c in M.resoudre(el)["cells"].items() if c["v"].get("fill"))
        assert got == attendus[r["op"]], (r["op"], got)
    assert res["status"] == {r["id"]: "ok" for r in regles}
    el = colonne([1.999999, 2, 3, 3.000001], regles=[seuil("between", 2, 3)])   # bornes incluses, écarts réels exclus
    assert sorted(M.resoudre(el)["cells"]) == ["r2", "r3"]


def test_d2_ex_aequo_unites_normalisees():
    assert selection(M.resoudre(VECTEURS_V144["d2_top1"])) == ["r1", "r2"]       # 0,07 (fraction) et 7 (points) : 7 % ex æquo
    assert selection(M.resoudre(VECTEURS_V144["d2_bottom1"])) == ["r1", "r2"]
    assert selection(M.resoudre(VECTEURS_V144["d2_sans_ex_aequo"])) == ["r1"]     # départage par clé de ligne (r1 < r2 < r3)
    el = copy.deepcopy(VECTEURS_V144["d2_sans_ex_aequo"]); el["content"]["rows"].reverse()
    assert selection(M.resoudre(el)) == ["r1"]                                    # indépendant de l'ordre des lignes
    res = M.resoudre(VECTEURS_V144["d2_constante_echelle"])                        # 7 %, 7 %, 700 bps : colonne constante
    assert {cellule(res, r)["fill"] for r in ("r1", "r2", "r3")} == {"#E99797"}
    el = cellules_formats([(0.07, PCT_F), (0.0700001, PCT_F), (None, PCT_F), ({"value": 1, "formula": {"expr": "=1/0", "state": "error", "error": "#DIV/0!"},
                                                                                "bindingId": None}, PCT_F)], [rang(5, "top", True)])
    assert selection(M.resoudre(el)) == ["r1", "r2"]                              # N > effectif ; manquant et erreur exclus
    el["style"]["conditionalRules"] = [rang(1, "bottom", True)]
    assert selection(M.resoudre(el)) == ["r1"]                                    # proches mais réellement différentes


def test_d3_unites_incompatibles_suspendues():
    res = M.resoudre(VECTEURS_V144["d3_eur_pct"])
    assert res["cells"] == {} and set(res["status"].values()) == {"incompatible-units"}
    assert M.resoudre(VECTEURS_V144["d3_eur_usd"])["status"]["k1"] == "incompatible-units"   # aucune conversion de devise
    assert M.resoudre(VECTEURS_V144["d3_num_pct"])["status"]["b1"] == "incompatible-units"
    res = M.resoudre(VECTEURS_V144["d3_pct_compatibles"])                         # fraction + points + bps : même famille
    assert res["status"] == {"k1": "ok", "b2": "ok"} and cellule(res, "r1")["fill"] and cellule(res, "r2")["bar"]["width"] == 60
    res = M.resoudre(VECTEURS_V144["d3_eur_homogene"])
    assert res["status"] == {"b1": "ok", "k2": "ok"} and cellule(res, "r2")["bar"]["width"] == 50


def test_d3_reactivation_et_regles_non_concernees():
    el = cellules_formats([(100, EUR), (250, EUR)], [bars(), sign(rid="s1"), seuil("gt", 0, rid="t1")])
    assert M.resoudre(el)["status"] == {"b1": "ok", "s1": "ok", "t1": "ok"}
    el["style"]["cellStyles"]["r2"]["v"]["format"] = PCT_F                       # actualisation : colonne devenue incompatible
    res = M.resoudre(el)
    assert res["status"] == {"b1": "incompatible-units", "s1": "ok", "t1": "ok"}  # signe et seuil (par cellule) continuent
    assert cellule(res, "r1") == {"color": "#167337", "bold": True, "fill": "#F7BFC4"} and "bar" not in cellule(res, "r2")
    el["style"]["cellStyles"]["r2"]["v"]["format"] = EUR                         # retour à des unités compatibles
    assert M.resoudre(el)["status"]["b1"] == "ok"
    assert el["style"]["conditionalRules"][0]["type"] == "bars"                  # règle jamais supprimée


# --- D4 : corpus commun de validation ------------------------------------------------------------------------
def sans(d, *cles):
    return {k: v for k, v in d.items() if k not in cles}


def avec(d, **kw):
    return {**d, **kw}


S, B, H = sign(), bars(), heat()
T, K = seuil("between", -2, 2, unit="pct"), rang(3)
PR, PT, PS = perm_ligne("r2"), perm_texte("Alpha"), perm_serie("S1")
CORPUS = [
    ("aucune règle", [], True), ("scénario financier", REGLES_FIN, True), ("six types minimaux", [S, B, H, T, K, PR], True),
    ("orphelines neutralisées", [avec(S, columnKey=None), avec(PR, rowKey=None), avec(PT, refColumnKey=None), avec(PR, id="p9", scope="cell", columnKey=None)], True),
    ("intervalle à bornes égales", [seuil("between", 1, 1)], True), ("couleur minuscule", [avec(S, positive="#abcdef")], True),
    ("50 règles", [avec(S, id=f"s{i}") for i in range(50)], True), ("n = 3.0", [avec(K, n=3.0)], True),
    ("texte 500 caractères astraux", [avec(PT, text="😀" * 500)], True), ("clé 200 caractères astraux", [avec(S, columnKey="é😀" * 100)], True),
    # invalides
    ("liste non tableau", {"0": S}, False), ("51 règles", [avec(S, id=f"s{i}") for i in range(51)], False), ("règle nulle", [None], False),
    ("règle tableau", [[S]], False), ("type inconnu", [avec(S, type="autre")], False), ("clé inconnue", [avec(S, extra=1)], False),
    ("id absent", [sans(S, "id")], False), ("id vide", [avec(S, id="")], False), ("id espace", [avec(S, id="a b")], False),
    ("id 65 caractères", [avec(S, id="a" * 65)], False), ("id en double", [S, avec(B, id="s1")], False), ("id numérique", [avec(S, id=1)], False),
    ("enabled absent", [sans(S, "enabled")], False), ("enabled texte", [avec(S, enabled="true")], False),
    ("columnKey absent", [sans(S, "columnKey")], False), ("columnKey vide", [avec(S, columnKey="")], False), ("columnKey nombre", [avec(S, columnKey=5)], False),
    ("columnKey 201", [avec(S, columnKey="c" * 201)], False), ("couleur courte", [avec(S, positive="#ABC")], False),
    ("couleur nulle signe", [avec(S, negative=None)], False), ("couleur absente barres", [sans(B, "positive")], False), ("bold absent signe", [sans(S, "bold")], False),
    ("three absent", [sans(H, "three")], False), ("mid absent", [sans(H, "mid")], False), ("three texte", [avec(H, three="oui")], False),
    ("style absent", [sans(T, "style")], False), ("style.fill absent", [avec(T, style={"color": None, "bold": True})], False),
    ("style.color absent", [avec(T, style={"fill": "#FF0000", "bold": False})], False), ("style.bold absent", [avec(T, style={"fill": "#FF0000", "color": None})], False),
    ("style clé inconnue", [avec(T, style=dict(st("#FF0000"), x=1))], False), ("style vide", [avec(T, style=st())], False),
    ("style couleur invalide", [avec(T, style=st("rouge"))], False), ("scope inconnu", [avec(T, scope="all")], False), ("scope absent", [sans(K, "scope")], False),
    ("op inconnu", [avec(T, op="ge")], False), ("a texte", [avec(T, a="1")], False), ("a booléen", [avec(T, a=True)], False),
    ("b inversé", [seuil("between", 3, 1)], False), ("b nul entre", [seuil("between", 1, None)], False), ("b absent hors intervalle", [sans(seuil("gt", 1), "b")], False),
    ("b renseigné hors intervalle", [avec(seuil("gt", 1), b=2)], False), ("unité inconnue", [avec(T, unit="eur")], False), ("unité absente", [sans(T, "unit")], False),
    ("n = 0", [avec(K, n=0)], False), ("n = 1001", [avec(K, n=1001)], False), ("n = 2.5", [avec(K, n=2.5)], False), ("n booléen", [avec(K, n=True)], False),
    ("n texte", [avec(K, n="3")], False), ("dir inconnu", [avec(K, dir="up")], False), ("ties absent", [sans(K, "ties")], False),
    ("match inconnu", [avec(PR, match="id")], False), ("rowKey absent", [sans(PR, "rowKey")], False), ("rowKey vide", [avec(PR, rowKey="")], False),
    ("text en trop (match row)", [avec(PR, text="x")], False), ("seriesId vide", [avec(PS, seriesId="")], False), ("seriesId absent", [sans(PS, "seriesId")], False),
    ("refColumnKey absent", [sans(PT, "refColumnKey")], False), ("text vide", [avec(PT, text="")], False), ("text 501 caractères", [avec(PT, text="x" * 501)], False),
    ("text nombre", [avec(PT, text=5)], False), ("rowKey en trop (match text)", [avec(PT, rowKey="r1")], False),
]


@pytest.mark.parametrize("nom,regles,valide", CORPUS, ids=[c[0] for c in CORPUS])
def test_d4_corpus_python(nom, regles, valide):
    assert (erreurs(regles) == []) is valide, (nom, erreurs(regles))


def test_d4_entier_geant_sans_exception():
    assert erreurs([avec(T, a=10 ** 400)]) and erreurs([avec(K, n=10 ** 400)])    # refusés, jamais d'erreur interne


def test_vecteurs_v144_deterministes_et_json():
    for nom, el in VECTEURS_V144.items():
        a = M.resoudre(el)
        assert a == M.resoudre(copy.deepcopy(el)), nom
        json.dumps(a)
