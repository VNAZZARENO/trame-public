"""D2.2 : le lecteur expose la convention numerique des abscisses (xscale), independamment de celle des ordonnees."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import excel_synthetique as X  # noqa: E402

from config import Settings  # noqa: E402
from trame import excel_source as E  # noqa: E402


def test_echelle_des_abscisses_independante_de_y(tmp_path):
    racine = tmp_path / "recette"
    racine.mkdir()
    cel = {"A1": ("s", "X"), "B1": ("s", "Y")}
    for i in range(2, 6):
        cel[f"A{i}"], cel[f"B{i}"] = ("n", 0.01 * i, 1), ("n", float(i))   # X au format %, Y nombre brut
    ser = {"name_ref": "F!$B$1", "cat_ref": "F!$A$2:$A$5", "val_ref": "F!$B$2:$B$5"}
    X.ecrire_classeur(racine / "S.xlsx", [{"name": "F", "cells": cel, "charts": [{"name": "Nuage", "type": "scatter", "series": [ser]}]}])
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(racine)}
    r = E.lire(reglages, {"chemin": "recette" + chr(92) + "S.xlsx"}, [{"type": "chart", "name": "Nuage", "sheet": "F"}])["resultats"][0]
    assert r["ok"], r
    s = r["objet"]["series"][0]
    assert s["xscale"] == "percent" and s["scale"] == "plain"
    assert s["points"][0]["x"] == 2.0 and s["points"][0]["y"] == 2.0     # X deja x100 par la lecture, une seule fois
    assert E._echelle([]) == "none"
