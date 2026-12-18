"""P10-18 correctif D13 — colonnes Excel mixtes (vraies dates + texte / nombre) : type des dates conservé au niveau de la
cellule, tri refusé explicitement (jamais alphabétique) ; changements de type à l'actualisation correctement rediagnostiqués.

Classeurs SYNTHÉTIQUES, VRAI lecteur Excel, modèle JavaScript réel sans navigateur ; empreintes des classeurs avant / après."""
import datetime as dt
import hashlib
import json

from config import Settings
from excel_synthetique import ecrire_classeur
from trame import excel_source as E
from test_p9_12_excel_modele import NODE, RACINE, _lancer, pytestmark  # noqa: F401


def ecrire(chemin, lignes):
    """lignes : [(libellé, ('d', 'AAAA-MM-JJ') | ('s', texte) | ('n', nombre) | None)]."""
    cel = {"A1": ("s", "Libellé", 4), "B1": ("s", "Valeur", 4)}
    for r, (nom, v) in enumerate(lignes, start=2):
        cel[f"A{r}"] = ("s", nom)
        if v and v[0] == "d":
            cel[f"B{r}"] = ("n", (dt.date.fromisoformat(v[1]) - dt.date(1899, 12, 30)).days, 2)
        elif v and v[0] == "s":
            cel[f"B{r}"] = ("s", v[1])
        elif v:
            cel[f"B{r}"] = ("n", v[1])
    ecrire_classeur(chemin, [{"name": "M", "cells": cel, "tables": [{"name": "T_M", "ref": f"A1:B{len(lignes) + 1}", "columns": [(1, "Libellé"), (2, "Valeur")]}]}])


CLASSEURS = {
    "AUDIT": [("A", ("d", "2026-01-31")), ("B", ("d", "2026-02-01")), ("C", ("s", "N/A"))],          # cas exact du contre-audit
    "VIDE": [("A", ("d", "2026-03-15")), ("B", None), ("C", ("d", "2025-12-31")), ("D", ("d", "2025-12-31"))],
    "NOMBRE": [("A", ("d", "2026-01-31")), ("B", ("n", 45000)), ("C", ("d", "2026-02-01"))],
    "CODES": [("A", ("s", "31/01/2026")), ("B", ("s", "01/02/2026")), ("C", ("s", "15/03/2025"))],
    "NOMBRES": [("A", ("n", 3)), ("B", ("n", 1)), ("C", ("n", 2))],
    # actualisations du même objet : dates → mixte → dates
    "T1": [("A", ("d", "2026-03-15")), ("B", ("d", "2026-01-31")), ("C", ("d", "2027-01-01"))],
    "T2": [("A", ("d", "2026-03-15")), ("B", ("s", "N/A")), ("C", ("d", "2027-01-01"))],
    "T3": [("A", ("d", "2024-06-30")), ("B", ("d", "2026-01-31")), ("C", ("d", "2025-01-01"))],
}


def test_dates_excel_colonnes_mixtes(tmp_path):
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(tmp_path)}
    for nom, lignes in CLASSEURS.items():
        ecrire(tmp_path / f"{nom}.xlsx", lignes)
    empreintes = lambda: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(tmp_path.glob("*.xlsx"))}  # noqa: E731
    avant = empreintes()
    sortie = {}
    for nom in CLASSEURS:
        res = E.lire(reglages, {"chemin": f"recette\\{nom}.xlsx"}, [{"type": "table", "name": "T_M", "sheet": "M"}])
        assert res["resultats"][0]["ok"], res
        sortie[nom] = {"source": res["source"], "sha": res["empreinte"]["sha256"], "obj": res["resultats"][0]["objet"]}
    types = [r["cells"][1].get("k") for r in sortie["AUDIT"]["obj"]["rows"]]
    print("types du lecteur (AUDIT) :", types)
    assert types == ["d", "d", "s"]
    chemin = tmp_path / "fixtures.json"
    chemin.write_text(json.dumps(sortie, ensure_ascii=False), encoding="utf-8")
    code, texte = _lancer(RACINE / "tests" / "p10_d13_dates_mixtes_excel.js", RACINE, chemin)
    print(texte)
    assert code == 0 and "TOUT OK" in texte, texte
    assert empreintes() == avant
