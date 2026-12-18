"""P10-18 correctifs D3 / D4 / D5 : tableaux reliés à Excel — ordre de la source distinct de l'ordre visuel trié, tri
automatique activé / désactivé, règle inexécutable, avertissements réels, libellés en double après modification locale.

Classeurs SYNTHÉTIQUES écrits pour ce test (excel_synthetique), lus par le VRAI lecteur Excel (trame.excel_source) ; modèle
JavaScript réel exécuté sans navigateur (Node de Playwright). Empreintes des classeurs contrôlées avant / après."""
import hashlib
import json

from config import Settings
from excel_synthetique import ecrire_classeur
from trame import excel_source as E
from test_p9_12_excel_modele import NODE, RACINE, _lancer, pytestmark  # noqa: F401

PCT = 1   # style « 0.00% » du classeur synthétique


def _classeur(chemin, lignes, colonnes=("Indice", "Perf")):
    cellules = {"A1": ("s", colonnes[0], 4), "B1": ("s", colonnes[1], 4)}
    for r, (nom, v) in enumerate(lignes, start=2):
        cellules[f"A{r}"] = ("s", nom)
        cellules[f"B{r}"] = ("n", v, PCT)
    ecrire_classeur(chemin, [{"name": "Perf", "cells": cellules,
                              "tables": [{"name": "T_Indices", "ref": f"A1:B{len(lignes) + 1}", "columns": [(1, colonnes[0]), (2, colonnes[1])]}]}])


VERSIONS = {
    # exemple obligatoire D3 : jour 1, jour 2 (ordre seul changé), jour 3 (valeurs changées)
    "J1": [("CAC 40", 0.02), ("Nasdaq", 0.08), ("MSCI World", 0.04)],
    "J2": [("MSCI World", 0.04), ("CAC 40", 0.02), ("Nasdaq", 0.08)],
    "J3": [("MSCI World", 0.03), ("CAC 40", 0.10), ("Nasdaq", 0.06)],
    "J4": [("CAC 40", 0.02), ("DAX", 0.05), ("Nasdaq", 0.08)],                     # insertion + suppression (libellés uniques)
    # D5 : libellés en double
    "D1": [("Fonds", 0.01), ("Fonds", 0.05), ("Autre", 0.03)],
    "D2": [("Fonds", 0.05), ("Fonds", 0.01), ("Autre", 0.03)],                      # doublons échangés dans Excel
    "D3": [("Fonds", 0.01), ("Fonds", 0.07), ("Autre", 0.03)],                      # valeur source modifiée
    "D4": [("Fonds", 0.01), ("Fonds", 0.05), ("Autre", 0.03), ("Fonds", 0.02)],     # insertion
}


def test_excel_ordre_source_tri_auto_avertissements_identites(tmp_path):
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(tmp_path)}
    for nom, lignes in VERSIONS.items():
        _classeur(tmp_path / f"{nom}.xlsx", lignes)
    empreintes = lambda: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(tmp_path.glob("*.xlsx"))}  # noqa: E731
    avant = empreintes()
    sortie = {}
    for nom in VERSIONS:
        res = E.lire(reglages, {"chemin": f"recette\\{nom}.xlsx"}, [{"type": "table", "name": "T_Indices", "sheet": "Perf"}])
        assert res["resultats"][0]["ok"], res
        sortie[nom] = {"source": res["source"], "sha": res["empreinte"]["sha256"], "obj": res["resultats"][0]["objet"]}
    chemin = tmp_path / "fixtures.json"
    chemin.write_text(json.dumps(sortie, ensure_ascii=False), encoding="utf-8")
    code, texte = _lancer(RACINE / "tests" / "p10_d3_d5_excel.js", RACINE, chemin)
    print(texte)
    assert code == 0 and "TOUT OK" in texte, texte
    assert empreintes() == avant                      # classeurs sources jamais modifiés par TRAME
