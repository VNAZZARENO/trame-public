"""P12-28 : les ERREURS DE CELLULES Excel ne bloquent plus l'importation ni l'actualisation d'un tableau.

Classeurs SYNTHÉTIQUES (excel_synthetique) lus par le VRAI lecteur (trame.excel_source) ; modèle JavaScript réel (contrats,
element-ops, formules, excel-automation) exécuté sans navigateur par Node de Playwright (tests/p12_28_erreurs_cellules.js).
Aucun fichier de production. Les empreintes des classeurs sources sont contrôlées avant / après (lecture seule).

Ce qui reste BLOQUANT (inchangé) : fichier absent, feuille ou objet absent, structure incompatible, valeur illisible, formule sans
résultat enregistré, en-tête de nom défini en erreur (il identifie la colonne), graphique avec une valeur en erreur."""
import hashlib
import json

import pytest

from config import Settings
from excel_synthetique import ecrire_classeur
from trame import excel_source as E
from test_p9_12_excel_modele import NODE, RACINE, _lancer, pytestmark  # noqa: F401

PCT, DATE, NOMBRE = 1, 2, 3
ENTETES = ("Libellé", "Perf", "Niveau", "Date", "Note")
LIGNES = [  # libellé, perf, niveau, date (série Excel), note
    ("Fonds A", 0.0125, 1234.5, 45291, "ok"),
    ("Fonds B", 0.02, 987.25, 45322, "ok"),
    ("Fonds C", -0.005, 100.0, 45351, "ok"),
    ("Fonds D", 0.01, 55.5, 45382, "ok"),
    ("Fonds E", 0.0, 0.0, 45412, "ok"),     # zéro LÉGITIME : ne doit jamais être confondu avec une erreur
]


def _cellules(surcharges):
    cel = {f"{'ABCDE'[i]}1": ("s", t, 4) for i, t in enumerate(ENTETES)}
    for r, (a, b, c, d, e) in enumerate(LIGNES, start=2):
        cel.update({f"A{r}": ("s", a), f"B{r}": ("n", b, PCT), f"C{r}": ("n", c, NOMBRE), f"D{r}": ("n", d, DATE), f"E{r}": ("s", e)})
    for ref, spec in surcharges.items():
        if spec is None:
            cel.pop(ref, None)
        else:
            cel[ref] = spec
    return cel


def classeur(chemin, surcharges=None, noms=()):
    ecrire_classeur(chemin, [{"name": "Perf", "cells": _cellules(surcharges or {}),
                              "tables": [{"name": "T_Erreurs", "ref": "A1:E6", "columns": [(i + 1, t) for i, t in enumerate(ENTETES)]}]}],
                    noms=noms)


TOUTES = {f"{c}{r}": ("e", "#N/A", {"B": PCT, "C": NOMBRE, "D": DATE, "E": 0}[c]) for c in "BCDE" for r in range(2, 7)}   # formats déclarés par Excel
VERSIONS = {
    "V0": {},                                                                       # aucune erreur : comportement de la base
    "V1": {"C3": ("e", "#DIV/0!")},                                                 # une erreur isolée
    "V2": {"B2": ("e", "#VALUE!"), "B3": ("e", "#N/A"), "B4": ("e", "#DIV/0!"),     # plusieurs types, sur plusieurs colonnes
           "C2": ("e", "#REF!"), "C3": ("e", "#NUM!"), "C4": ("e", "#NAME?"), "D2": ("e", "#NULL!"), "D3": ("ec", "#SPILL!")},
    "V3": TOUTES,                                                                   # uniquement des erreurs dans les données
    "V4": {"B2": ("n", 0.05, PCT), "B3": ("e", "#N/A"), "B4": None,                 # mélange : nombre, erreur, vide, textes lookalike
           "C2": ("s", "#N/A"), "C3": ("f", 'BDP("X","PX_LAST")', "#N/A Requesting Data..."), "C4": ("ec", "#DIV/0!"), "C5": None,
           "D3": ("e", "#N/A"), "E2": ("s", "#VALEUR!"), "E3": ("e", "#VALUE!"), "E4": ("n", 0.0), "E5": ("s", "")},
    "V5": {"C3": ("e", "#REF!")},                                                   # erreur d'un autre type (V1 → V5)
    "V6": {"C3": ("e", "#DIV/0!"), "B5": ("e", "#N/A")},                            # V1 + une seconde erreur
}


@pytest.fixture(scope="module")
def banc(tmp_path_factory):
    d = tmp_path_factory.mktemp("p12_28")
    reglages = Settings(data_dir=d / "data")
    reglages.excel_racines = {"recette": str(d)}
    for nom, surcharges in VERSIONS.items():
        classeur(d / f"{nom}.xlsx", surcharges)
    return reglages, d


def lire(reglages, nom, objet=None):
    objet = objet or {"type": "table", "name": "T_Erreurs", "sheet": "Perf"}
    return E.lire(reglages, {"chemin": f"recette\\{nom}.xlsx"}, [objet])["resultats"][0]


def cell(r, ligne, col):
    return r["objet"]["rows"][ligne]["cells"][col]


def test_base_sans_erreur_inchangee(banc):
    reglages, _ = banc
    r = lire(reglages, "V0")
    assert r["ok"] and "warnings" not in r["objet"] and "cellErrors" not in r["objet"]
    z = cell(r, 4, 2)
    assert (z["k"], z["v"], z["fmt"]) == ("n", 0.0, {"kind": "number", "decimals": 2})
    assert cell(r, 0, 1)["fmt"] == {"kind": "percent", "decimals": 2} and cell(r, 0, 1)["v"] == 1.25   # convention du lecteur : % × 100


def test_erreur_isolee_importee_sans_blocage(banc):
    reglages, _ = banc
    r = lire(reglages, "V1")
    assert r["ok"], r
    o = r["objet"]
    assert o["cellErrorCount"] == 1 and o["cellErrors"] == [{"ref": "C3", "code": "#DIV/0!", "texte": False}]
    assert "1 cellule(s) en erreur Excel" in o["warnings"][0] and "C3 (#DIV/0!)" in o["warnings"][0] and "zéro" in o["warnings"][0]
    c = cell(r, 1, 2)
    assert c["k"] == "e" and c["v"] == "#DIV/0!"                                  # jamais 0, jamais un nombre
    base = lire(reglages, "V0")
    for i, ligne in enumerate(o["rows"]):                                          # toutes les AUTRES cellules identiques à V0
        for j, x in enumerate(ligne["cells"]):
            if (i, j) != (1, 2):
                assert x == base["objet"]["rows"][i]["cells"][j]
    assert len(o["rows"]) == 5 and len(o["columns"]) == 5                          # aucune ligne ni colonne retirée
    assert o["signature"] != base["objet"]["signature"]                           # l'apparition de l'erreur change la signature


def test_plusieurs_types_d_erreurs(banc):
    reglages, _ = banc
    r = lire(reglages, "V2")
    assert r["ok"], r
    codes = {e["ref"]: e["code"] for e in r["objet"]["cellErrors"]}
    assert codes == {"B2": "#VALUE!", "B3": "#N/A", "B4": "#DIV/0!", "C2": "#REF!", "C3": "#NUM!", "C4": "#NAME?", "D2": "#NULL!", "D3": "#SPILL!"}
    assert r["objet"]["cellErrorCount"] == 8
    assert all(cell(r, i, j)["k"] == "e" for (i, j) in ((0, 1), (1, 1), (2, 1), (0, 2), (1, 2), (2, 2), (0, 3), (1, 3)))
    assert cell(r, 3, 1)["k"] == "n" and cell(r, 4, 1) == lire(reglages, "V0")["objet"]["rows"][4]["cells"][1]   # voisines intactes


def test_uniquement_des_erreurs(banc):
    reglages, _ = banc
    r = lire(reglages, "V3")
    assert r["ok"], r
    o = r["objet"]
    assert o["cellErrorCount"] == 20 and [x["label"] for x in o["rows"]] == [l[0] for l in LIGNES]   # libellés conservés
    assert all(c["k"] == "e" and c["v"] == "#N/A" for ligne in o["rows"] for c in ligne["cells"][1:])
    assert [c["scale"] for c in o["columns"]] == ["none"] * 5                      # aucune convention numérique inventée
    assert o["rows"][0]["cells"][1]["fmt"] == {"kind": "percent", "decimals": 2} and o["rows"][0]["cells"][2]["fmt"] == {"kind": "number", "decimals": 2}
    assert "fmt" not in o["rows"][0]["cells"][3] and "fmt" not in o["rows"][0]["cells"][4]   # date / Standard : aucun format numérique déclaré


def test_melange_et_distinction_erreur_texte_vide_zero(banc):
    reglages, _ = banc
    r = lire(reglages, "V4")
    assert r["ok"], r
    k = lambda i, j: cell(r, i, j)["k"]  # noqa: E731
    assert k(0, 1) == "n" and cell(r, 0, 1)["v"] == 5.0 and cell(r, 0, 1)["fmt"]["kind"] == "percent"   # nombre valide (pourcentage × 100) conservé
    assert k(1, 1) == "e" and k(2, 1) == "vide"                                    # erreur ≠ cellule vide
    assert k(0, 2) == "s" and cell(r, 0, 2)["v"] == "#N/A"                         # constante TEXTE « #N/A » ≠ erreur Excel typée
    assert k(1, 2) == "e" and cell(r, 1, 2)["txt"] == 1 and cell(r, 1, 2)["v"] == "#N/A Requesting Data..."   # message Bloomberg d'une formule
    assert k(2, 2) == "e" and cell(r, 2, 2)["v"] == "#DIV/0!" and "f" not in cell(r, 2, 2)   # erreur typée sans formule
    assert k(3, 2) == "vide"
    assert k(1, 3) == "e"
    assert k(0, 4) == "s" and cell(r, 0, 4)["v"] == "#VALEUR!"                     # texte lookalike
    assert k(1, 4) == "e" and cell(r, 1, 4)["v"] == "#VALUE!"
    assert k(2, 4) == "n" and cell(r, 2, 4)["v"] == 0.0                            # zéro valide ≠ erreur ≠ vide
    refs = {e["ref"] for e in r["objet"]["cellErrors"]}
    assert refs == {"B3", "C3", "C4", "D3", "E3"}                                  # les textes lookalike et le zéro ne comptent pas


def test_formule_sans_resultat_et_valeur_illisible_restent_bloquantes(tmp_path):
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(tmp_path)}
    classeur(tmp_path / "NR.xlsx", {"C3": ("fnr", "B2*2"), "B4": ("e", "#N/A")})
    r = lire(reglages, "NR")
    assert r["ok"] is False and "sans résultat enregistré" in r["erreur"] and "dernières données valides conservées" in r["erreur"]
    assert [c["ref"] for c in r["cellules"]] == ["C3"]                             # l'erreur B4 n'est plus une raison de refus
    classeur(tmp_path / "ILL.xlsx", {"C3": ("ill", "abc"), "B4": ("e", "#N/A")})
    r = lire(reglages, "ILL")
    assert r["ok"] is False and "illisible" in r["erreur"] and [c["ref"] for c in r["cellules"]] == ["C3"]


def test_erreurs_de_connexion_et_de_structure_restent_bloquantes(banc):
    reglages, d = banc
    with pytest.raises(E.ErreurExcel) as exc:
        E.lire(reglages, {"chemin": "recette\\Absent.xlsx"}, [{"type": "table", "name": "T_Erreurs", "sheet": "Perf"}])
    assert exc.value.statut == 404
    assert lire(reglages, "V1", {"type": "table", "name": "T_Erreurs", "sheet": "Inexistante"})["ok"] is False
    assert "introuvable" in lire(reglages, "V1", {"type": "table", "name": "T_Erreurs", "sheet": "Inexistante"})["erreur"]
    assert lire(reglages, "V1", {"type": "table", "name": "Inconnu", "sheet": "Perf"})["ok"] is False
    (d / "Corrompu.xlsx").write_bytes(b"PK\x03\x04pas un classeur")
    with pytest.raises(E.ErreurExcel):
        E.lire(reglages, {"chemin": "recette\\Corrompu.xlsx"}, [{"type": "table", "name": "T_Erreurs", "sheet": "Perf"}])
    with pytest.raises(E.ErreurExcel) as exc:
        E.lire(reglages, {"chemin": "..\\evasion.xlsx"}, [{"type": "table", "name": "T_Erreurs", "sheet": "Perf"}])
    assert exc.value.statut == 403


def test_nom_defini_en_tete_en_erreur_bloquant_donnees_en_erreur_acceptees(tmp_path):
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(tmp_path)}
    noms = [("Plage_E", "Perf!$A$1:$E$6", None, False)]
    classeur(tmp_path / "N1.xlsx", {"B3": ("e", "#N/A")}, noms=noms)
    r = lire(reglages, "N1", {"type": "name", "name": "Plage_E", "sheet": "Perf", "scope": None})
    assert r["ok"] and r["objet"]["cellErrorCount"] == 1 and cell(r, 1, 1)["v"] == "#N/A"   # données en erreur : acceptées
    classeur(tmp_path / "N2.xlsx", {"C1": ("e", "#REF!")}, noms=noms)
    r = lire(reglages, "N2", {"type": "name", "name": "Plage_E", "sheet": "Perf", "scope": None})
    assert r["ok"] is False and "En-tête C1" in r["erreur"]                          # l'en-tête identifie la colonne : refus conservé


def test_graphique_avec_valeur_en_erreur_reste_refuse(banc):
    """Périmètre de la TASK : les TABLEAUX. Un graphique dont une valeur est en erreur reste refusé (limitation documentée)."""
    reglages, d = banc
    cel = {"A1": ("s", "Cat"), "B1": ("s", "S1")}
    for i in range(2, 6):
        cel[f"A{i}"], cel[f"B{i}"] = ("s", f"C{i}"), ("n", float(i))
    cel["B3"] = ("e", "#N/A")
    ecrire_classeur(d / "G.xlsx", [{"name": "F", "cells": cel, "charts": [{"name": "G", "type": "line", "title": "t",
                    "series": [{"name_ref": "F!$B$1", "cat_ref": "F!$A$2:$A$5", "val_ref": "F!$B$2:$B$5"}]}]}])
    r = lire(banc[0], "G", {"type": "chart", "name": "G", "sheet": "F"})
    assert r["ok"] is False and "en erreur" in r["erreur"]


def test_modele_javascript_import_actualisation_formules(banc, tmp_path):
    """Modèle réel (build / compare / apply / moteur de formules) sur les sorties RÉELLES du lecteur."""
    reglages, d = banc
    avant = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.glob("*.xlsx"))}
    sortie = {}
    for nom in VERSIONS:
        res = E.lire(reglages, {"chemin": f"recette\\{nom}.xlsx"}, [{"type": "table", "name": "T_Erreurs", "sheet": "Perf"}])
        assert res["resultats"][0]["ok"], (nom, res)
        sortie[nom] = {"source": res["source"], "sha": res["empreinte"]["sha256"], "obj": res["resultats"][0]["objet"]}
    chemin = tmp_path / "fixtures.json"
    chemin.write_text(json.dumps(sortie, ensure_ascii=False), encoding="utf-8")
    code, texte = _lancer(RACINE / "tests" / "p12_28_erreurs_cellules.js", RACINE, chemin)
    print(texte)
    assert code == 0 and "TOUT OK" in texte, texte
    # parité Workspace (JavaScript) / serveur pour le texte d'une erreur conservée
    parite = json.loads(next(l for l in texte.splitlines() if l.startswith("PARITE "))[len("PARITE "):])
    assert parite and all(E.texte_erreur(c) == v for c, v in parite.items()), parite
    assert parite["#VALUE!"] == "#VALEUR!" and parite["#NUM!"] == "#NOMBRE!" and parite["#N/A Requesting Data..."] == "#N/A Requesting Data..." and parite[""] == "#ERREUR"
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.glob("*.xlsx"))} == avant   # sources jamais modifiées
