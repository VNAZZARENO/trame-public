"""P11-37 C : identification des lignes PAR POSITION (tableaux Excel à libellés identiques ou vides).

Classeurs SYNTHÉTIQUES (scénario de la capture : Fonds A/B/C répétés, VL 100 à 180, Performance) lus par le VRAI lecteur Excel
(trame.excel_source) ; modèle JavaScript réel exécuté sans navigateur (Node de Playwright) ; empreintes SHA-256 des classeurs
contrôlées avant / après : TRAME ne les modifie jamais. Le JavaScript s'exécute à l'identique sur la version de départ (V173) :
la partie « défaut » y est reproduite, la partie « correction » y échoue."""
import hashlib
import json
import os
from pathlib import Path

from config import Settings
from excel_synthetique import ecrire_classeur
from trame import excel_source as E
from test_p9_12_excel_modele import NODE, RACINE, _lancer, pytestmark  # noqa: F401

NOMS = ["Fonds A", "Fonds B", "Fonds C"] * 3
VL = [100, 110, 120, 130, 140, 150, 160, 170, 180]
PERF = [0.05, 0.08, 0.12, 0.15, 0.19, 0.22, 0.26, 0.29, 0.33]


def _classeur(chemin, lignes, colonnes=("Fonds", "VL", "Performance"), extra=None):
    """lignes : [(libellé, VL, perf[, extra])] ; libellé None = cellule vide."""
    cel = {f"{'ABCD'[k]}1": ("s", nom, 4) for k, nom in enumerate(colonnes)}
    for r, ligne in enumerate(lignes, start=2):
        if ligne[0] is not None:
            cel[f"A{r}"] = ("s", ligne[0])
        cel[f"B{r}"] = ("n", ligne[1])
        cel[f"C{r}"] = ("n", ligne[2], 1)
        if len(colonnes) == 4:
            cel[f"D{r}"] = ("n", ligne[3])
    cols = [(i + 1, c) for i, c in enumerate(colonnes)]
    fin = len(lignes) + 1
    ecrire_classeur(chemin, [{"name": "FEUILLE1", "cells": cel,
                              "tables": [{"name": "TABLEAU_DE_TEST", "ref": f"A1:{'ABCD'[len(colonnes) - 1]}{fin}", "columns": cols}]}])


def _base():
    return list(zip(NOMS, VL, PERF))


def _versions():
    v = {"P0": _base()}
    p1 = _base(); p1[4] = (p1[4][0], 20, p1[4][2]); v["P1"] = p1                                  # la modification de la capture : 140 -> 20
    v["P1B"] = list(p1); v["P1B"][0] = ("Fonds A", 101, PERF[0])                                  # deuxième modification (actualisations successives)
    v["P2"] = _base() + [("Fonds A", 190, 0.36)]                                                  # ligne ajoutée
    p3 = _base(); del p3[3]; v["P3"] = p3                                                         # ligne supprimée au milieu
    p4 = _base(); p4[0], p4[1] = p4[1], p4[0]; v["P4"] = p4                                       # deux lignes échangées
    v["P5"] = [(None, 1, 0.01), (None, 2, 0.02), ("Fonds A", 3, 0.03)]                            # libellés vides
    v["P5B"] = [(None, 9, 0.01), (None, 2, 0.02), ("Fonds A", 3, 0.03)]                           # ... valeur modifiée
    v["U0"] = [("Fonds A", 1, 0.01), ("Fonds B", 2, 0.02), ("Fonds C", 3, 0.03)]                  # libellés uniques (mode par libellé)
    v["U1"] = [("Fonds A", 1, 0.01), ("Fonds B", 5, 0.02), ("Fonds C", 3, 0.03)]
    v["U2"] = [("Fonds C", 3, 0.03), ("Fonds A", 1, 0.01), ("Fonds B", 2, 0.02)]                  # ordre changé
    return v


def test_identification_par_position(tmp_path):
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(tmp_path)}
    for nom, lignes in _versions().items():
        _classeur(tmp_path / f"{nom}.xlsx", lignes)
    _classeur(tmp_path / "P6.xlsx", [(n, v, p, 7) for n, v, p in _base()], colonnes=("Fonds", "VL", "Performance", "Encours"))   # colonne ajoutée
    empreintes = lambda: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(tmp_path.glob("*.xlsx"))}  # noqa: E731
    avant = empreintes()
    sortie = {}
    for nom in list(_versions()) + ["P6"]:
        res = E.lire(reglages, {"chemin": f'  "{tmp_path}\\{nom}.xlsx"  '},   # chemin absolu entre guillemets, comme « Copier en tant que chemin »
                     [{"type": "table", "name": "TABLEAU_DE_TEST", "sheet": "FEUILLE1"}])
        assert res["resultats"][0]["ok"], res
        sortie[nom] = {"source": res["source"], "sha": res["empreinte"]["sha256"], "obj": res["resultats"][0]["objet"]}
    chemin = tmp_path / "fixtures.json"
    chemin.write_text(json.dumps(sortie, ensure_ascii=False), encoding="utf-8")
    code, texte = _lancer(RACINE / "tests" / "p11_37_identite_position.js", RACINE, chemin)
    print(texte)
    if os.environ.get("TRAME_P11_37_PREUVES"):
        d = Path(os.environ["TRAME_P11_37_PREUVES"])
        d.mkdir(parents=True, exist_ok=True)
        (d / "journal-identite-position.txt").write_text(texte, encoding="utf-8")
        (d / "empreintes-classeurs-synthetiques.json").write_text(json.dumps({"avant": avant, "apres": empreintes()}, indent=1), encoding="utf-8")
    assert code == 0 and "TOUT OK" in texte, texte
    assert empreintes() == avant      # classeurs sources jamais modifiés par TRAME
