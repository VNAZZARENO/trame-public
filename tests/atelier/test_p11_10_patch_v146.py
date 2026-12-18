"""P11-10 PATCH V146 — D6 (débordements numériques) et D7 (identifiants spéciaux des validateurs), moteur Python.

Les MÊMES vecteurs et le MÊME corpus sont confrontés au moteur JavaScript par test_p11_10_patch_v146_workspace.py.
D5 (15 chiffres significatifs, acceptée par l'utilisateur pour la mise en forme conditionnelle seulement) : documentée et
vérifiée ici (données d'origine intactes, convention propre au moteur de mise en forme). Données synthétiques.
"""
from __future__ import annotations

import copy
import json
import math
import re

import pytest

from trame import mise_en_forme_conditionnelle as M
from test_p11_10_mise_en_forme_conditionnelle import bars, cellule, colonne, erreurs, heat, perm_ligne, rang, seuil, sign, st, tableau
from test_p11_10_patch_v144 import BPS, PCT_F, PCT_P, cellules_formats

MAXD = 1.7976931348623157e308
HEXA = re.compile(r"#[0-9A-F]{6}")
LOW, MID, HIGH = "#E99797", "#FFF4D7", "#8BC99A"

VECTEURS_V146 = {
    "d6_echelle2_signes_mixtes": colonne([-1.5e308, 0, 1.5e308], regles=[heat(three=False)]),
    "d6_echelle3_signes_mixtes": colonne([-1.5e308, 0, 1.5e308, -7.5e307], regles=[heat()]),
    "d6_echelle3_positifs": colonne([1e308, 1.25e308, 1.5e308], regles=[heat()]),
    "d6_echelle2_negatifs": colonne([-MAXD, -MAXD / 2, -1e-300], regles=[heat(three=False)]),
    "d6_limite_doubles": colonne([MAXD, -MAXD, 5e-324, -5e-324], regles=[heat(three=False), bars(rid="b2"), rang(1, rid="k2")]),
    "d6_constante_geante": colonne([MAXD, MAXD], regles=[heat(), heat(three=False, rid="h2")]),
    "d6_barres_geantes": colonne([-MAXD, MAXD / 2, 1e-300], regles=[bars()]),
    "d6_conversions": cellules_formats([(1.7e308, PCT_F), (0.05, PCT_F), (5e-324, BPS), (300, BPS), (1.7e306, PCT_F), (MAXD, PCT_P)],
                                       [bars(), heat(rid="h2"), seuil("gt", 1, unit="pct", rid="t2")]),
    "d6_seuil_limite": colonne([MAXD, 1e308], regles=[seuil("gte", MAXD), seuil("lt", MAXD, rid="t2", style=st(None, "#FF0000"))]),
    "d6_reporting": cellules_formats([(0.0731, PCT_F), (-0.0123, PCT_F), (2.5, PCT_P), (150, BPS)], [heat(), bars(rid="b2")]),
    "d7_identifiants": colonne([1, -2, 3], regles=[dict(sign(), id=i) if n % 2 == 0 else dict(bars(), id=i) for n, i in
                                                   enumerate(("constructor", "toString", "__proto__", "hasOwnProperty", "valueOf", "regle_1"))]),
    "d7_cles_de_ligne": tableau(["v"], [("constructor", {"v": 1}), ("__proto__", {"v": -2}), ("toString", {"v": 3})], None,
                                [perm_ligne("__proto__", rid="__proto__"), sign(rid="constructor"), bars(rid="valueOf")]),
}


def couleurs_et_barres(res):
    for cs in res["cells"].values():
        for c in cs.values():
            for k in ("fill", "color"):
                if k in c:
                    assert HEXA.fullmatch(c[k]), c
            if "bar" in c:
                b = c["bar"]
                assert all(math.isfinite(b[k]) for k in ("left", "width")) and 0 <= b["left"] <= 100 and 0 <= b["width"] <= 100 - b["left"] + 1e-9, b


@pytest.mark.parametrize("nom", list(VECTEURS_V146))
def test_d6_aucun_nan_couleurs_valides_barres_bornees(nom):
    res = M.resoudre(VECTEURS_V146[nom])
    json.dumps(res, allow_nan=False)
    couleurs_et_barres(res)


def test_d6_couleurs_exactes_extremites_et_centre():
    res = M.resoudre(VECTEURS_V146["d6_echelle2_signes_mixtes"])   # (0 - min) / (max - min) = 0,5 sans débordement
    assert [cellule(res, r)["fill"] for r in ("r1", "r2", "r3")] == [LOW, M.melange(LOW, HIGH, 0.5), HIGH]
    res = M.resoudre(VECTEURS_V146["d6_echelle3_signes_mixtes"])   # centre = 0
    assert [cellule(res, r)["fill"] for r in ("r1", "r2", "r3", "r4")] == [LOW, MID, HIGH, M.melange(LOW, MID, 0.5)]
    res = M.resoudre(VECTEURS_V146["d6_echelle3_positifs"])         # centre = milieu min/max (min + max déborde)
    assert [cellule(res, r)["fill"] for r in ("r1", "r2", "r3")] == [LOW, MID, HIGH]
    res = M.resoudre(VECTEURS_V146["d6_echelle2_negatifs"])
    assert cellule(res, "r1")["fill"] == LOW and cellule(res, "r3")["fill"] == HIGH and cellule(res, "r2")["fill"] == M.melange(LOW, HIGH, 0.5)
    res = M.resoudre(VECTEURS_V146["d6_constante_geante"])
    assert cellule(res, "r1")["fill"] == MID and res["status"] == {"h1": "ok", "h2": "ok"}


def test_d6_limites_barres_et_classement():
    res = M.resoudre(VECTEURS_V146["d6_limite_doubles"])
    assert cellule(res, "r1")["fill"] == HIGH and cellule(res, "r2")["fill"] == LOW
    assert cellule(res, "r1")["bar"] == {"left": 50, "width": 50.0, "color": "#83CFA1", "zero": 50}
    assert cellule(res, "r2")["bar"]["left"] == 0 and cellule(res, "r2")["bar"]["width"] == 50.0
    assert cellule(res, "r3")["bar"]["width"] == 0                      # 5e-324 / M : 0 par sous-dépassement (fini, aucune barre dessinée)
    res = M.resoudre(VECTEURS_V146["d6_barres_geantes"])
    assert cellule(res, "r1")["bar"]["left"] == 0 and cellule(res, "r2")["bar"]["width"] == M.normaliser(MAXD / 2, 0) / MAXD * 50   # ≈ 25 (D5 : 15 chiffres)


def test_d6_conversions_non_representables_exclues():
    """1,7e308 en fraction (×100 → 1,7e310) et 5e-324 en bps (÷100 → sous le plus petit double) ne sont pas représentables
    après conversion : exclus comme les autres valeurs invalides (vides, non finies), identiquement dans les deux moteurs."""
    el = VECTEURS_V146["d6_conversions"]
    assert M.numerique(el, el["content"]["rows"][0], "v") is None and M.numerique(el, el["content"]["rows"][2], "v") is None
    assert M.numerique(el, el["content"]["rows"][4], "v")[0] == 1.7e308 and M.numerique(el, el["content"]["rows"][5], "v")[0] == MAXD
    res = M.resoudre(el)
    assert "r1" not in res["cells"] and "r3" not in res["cells"]
    assert res["status"] == {"b1": "ok", "h2": "ok", "t2": "ok"} and all(cellule(res, r)["fill"] and cellule(res, r)["bar"] for r in ("r2", "r4", "r5", "r6"))
    assert M.normaliser(1.7e308, 2) != M.normaliser(1.7e308, 2) and M.normaliser(5e-324, -2) != M.normaliser(5e-324, -2)   # NaN : non représentable


def test_d6_seuil_et_arrondi_au_voisinage_de_la_limite():
    assert M.normaliser(MAXD, 0) == MAXD          # arrondi à 15 chiffres débordant : le double exact est conservé
    res = M.resoudre(VECTEURS_V146["d6_seuil_limite"])
    assert cellule(res, "r1")["fill"] == "#F7BFC4" and cellule(res, "r2")["color"] == "#FF0000"


def test_d6_valeurs_habituelles_inchangees():
    res = M.resoudre(VECTEURS_V146["d6_reporting"])   # 7,31 %, -1,23 %, 2,5 %, 1,5 % : extrémités et barres usuelles
    assert cellule(res, "r1")["fill"] == HIGH and cellule(res, "r2")["fill"] == LOW
    assert cellule(res, "r1")["bar"]["width"] == 50 and cellule(res, "r2")["bar"]["left"] == 50 - 1.23 / 7.31 * 50


def test_d5_convention_isolee_donnees_intactes():
    el = colonne([1_000_000_000_000_001, 1_000_000_000_000_000], regles=[seuil("eq", 1_000_000_000_000_000)])
    avant = copy.deepcopy(el)
    res = M.resoudre(el)
    assert sorted(res["cells"]) == ["r1", "r2"]   # 16e chiffre ignoré : limitation ACCEPTÉE pour la mise en forme seulement
    assert el == avant and el["content"]["rows"][0]["cells"]["v"]["value"] == 1_000_000_000_000_001   # valeur brute intacte


# --- D7 : identifiants spéciaux -----------------------------------------------------------------------------------
SPECIAUX = ("constructor", "toString", "__proto__", "hasOwnProperty", "valueOf")
CORPUS_V146 = ([(f"id {i}", [dict(sign(), id=i)], True) for i in SPECIAUX]
               + [("ids spéciaux ensemble", [dict(sign(), id=i) for i in SPECIAUX] + [dict(bars(), id="regle_1")], True),
                  ("id spécial en double", [dict(sign(), id="__proto__"), dict(bars(), id="__proto__")], False),
                  ("constructor en double", [dict(sign(), id="constructor"), dict(bars(), id="constructor")], False),
                  ("id ordinaire en double", [dict(sign(), id="cf1"), dict(bars(), id="cf1")], False),
                  ("id invalide point", [dict(sign(), id="a.b")], False), ("id invalide crochet", [dict(sign(), id="__proto__[]")], False),
                  ("clés de ligne spéciales", [perm_ligne("__proto__"), dict(perm_ligne("constructor"), id="p2")], True)])


@pytest.mark.parametrize("nom,regles,valide", CORPUS_V146, ids=[c[0] for c in CORPUS_V146])
def test_d7_corpus_python(nom, regles, valide):
    assert (erreurs(regles) == []) is valide, (nom, erreurs(regles))


def test_d7_resolution_avec_identifiants_speciaux():
    res = M.resoudre(VECTEURS_V146["d7_identifiants"])
    assert res["status"] == {i: "ok" for i in SPECIAUX + ("regle_1",)}
    res = M.resoudre(VECTEURS_V146["d7_cles_de_ligne"])
    assert res["status"] == {"__proto__": "ok", "constructor": "ok", "valueOf": "ok"}
    assert cellule(res, "__proto__")["fill"] == "#FF5151" and cellule(res, "constructor")["color"] == "#167337"
