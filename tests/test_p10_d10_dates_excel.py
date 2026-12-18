"""P10-18 correctif D10 — vraies dates Excel triées chronologiquement (import et actualisation).

Classeurs SYNTHÉTIQUES (vraies cellules date : numéro de série + format « dd/mm/yyyy »), lus par le VRAI lecteur Excel ;
modèle JavaScript réel sans navigateur. Une colonne de codes texte ressemblant à des dates reste du texte (aucune conversion
arbitraire). Empreintes des classeurs avant / après."""
import datetime as dt
import hashlib
import json

from config import Settings
from excel_synthetique import ecrire_classeur
from trame import excel_source as E
from test_p9_12_excel_modele import NODE, RACINE, _lancer, pytestmark  # noqa: F401

DATE = 2   # style « dd/mm/yyyy » du classeur synthétique


def serie(j):
    return (dt.date.fromisoformat(j) - dt.date(1899, 12, 30)).days


def classeur(chemin, lignes):
    cel = {"A1": ("s", "Libellé", 4), "B1": ("s", "Date", 4), "C1": ("s", "Code", 4)}
    for r, (nom, jour, code) in enumerate(lignes, start=2):
        cel[f"A{r}"] = ("s", nom)
        if jour:
            cel[f"B{r}"] = ("n", serie(jour), DATE)
        cel[f"C{r}"] = ("s", code)
    ecrire_classeur(chemin, [{"name": "Dates", "cells": cel, "tables": [{"name": "T_Dates", "ref": f"A1:C{len(lignes) + 1}",
                                                                          "columns": [(1, "Libellé"), (2, "Date"), (3, "Code")]}]}])


V1 = [("A", "2026-03-15", "01/02/2026"), ("B", "2026-01-31", "15/03/2026"), ("C", "2025-12-31", "X1"),
      ("D", "2026-02-01", "31/01/2026"), ("E", "2026-01-31", "Y"), ("F", None, "Z")]
V2 = [("F", "2024-06-30", "Z"), ("A", "2027-01-01", "01/02/2026"), ("C", "2025-12-31", "X1"), ("B", "2026-01-31", "15/03/2026"),
      ("D", "2026-02-01", "31/01/2026"), ("E", "2026-01-31", "Y")]


def test_dates_excel_tri_chronologique(tmp_path):
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(tmp_path)}
    classeur(tmp_path / "D1.xlsx", V1)
    classeur(tmp_path / "D2.xlsx", V2)
    empreintes = lambda: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(tmp_path.glob("*.xlsx"))}  # noqa: E731
    avant = empreintes()
    sortie = {}
    for nom in ("D1", "D2"):
        res = E.lire(reglages, {"chemin": f"recette\\{nom}.xlsx"}, [{"type": "table", "name": "T_Dates", "sheet": "Dates"}])
        assert res["resultats"][0]["ok"], res
        sortie[nom] = {"source": res["source"], "sha": res["empreinte"]["sha256"], "obj": res["resultats"][0]["objet"]}
    assert [c[1]["k"] for c in [r["cells"] for r in sortie["D1"]["obj"]["rows"]][:5]] == ["d"] * 5   # vraies dates côté lecteur
    chemin = tmp_path / "fixtures.json"
    chemin.write_text(json.dumps(sortie, ensure_ascii=False), encoding="utf-8")
    code, texte = _lancer(RACINE / "tests" / "p10_d10_dates_excel.js", RACINE, chemin)
    print(texte)
    assert code == 0 and "TOUT OK" in texte, texte
    assert empreintes() == avant
