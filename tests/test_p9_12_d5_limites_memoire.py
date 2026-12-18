"""P9-12 D5 : toute donnee du XML qui dimensionne une allocation est controlee AVANT d'allouer (lecteur Excel).

Aucune allocation massive n'est jamais provoquee : les cas « enormes » ne sont executes qu'APRES correctif (variable
P9_AVANT=1 pour rejouer les seuls cas sans danger sur l'ancien code)."""
import os
import sys
import tracemalloc
from pathlib import Path

import pytest
from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from trame import excel_source as E  # noqa: E402

AVANT = os.environ.get("P9_AVANT") == "1"
dangereux = pytest.mark.skipif(AVANT, reason="cas qui allouerait massivement sur l'ancien code : jamais execute")
C = "http://schemas.openxmlformats.org/drawingml/2006/chart"


def noeud(points="", ptcount=None):
    pc = f'<c:ptCount val="{ptcount}"/>' if ptcount is not None else ""
    return etree.fromstring(f'<c:numLit xmlns:c="{C}">{pc}{points}</c:numLit>')


def pts(n, debut=0):
    return "".join(f'<c:pt idx="{i}"><c:v>{i}</c:v></c:pt>' for i in range(debut, debut + n))


def test_nombre_autorise():
    assert len(E._valeurs_litterales(noeud(pts(10), 10))) == 10


def test_exactement_5000_points():
    assert len(E._valeurs_litterales(noeud(pts(5000), 5000))) == 5000


def test_5001_points_refuses_sans_allocation():
    with pytest.raises(E.ErreurObjet, match="trop longue"):
        E._valeurs_litterales(noeud("", 5001))


def test_5001_points_presents_refuses():
    with pytest.raises(E.ErreurObjet):
        E._valeurs_litterales(noeud(pts(5001), 5001))


def test_indice_negatif_refuse():
    with pytest.raises(E.ErreurObjet, match="indice"):
        E._valeurs_litterales(noeud('<c:pt idx="-1"><c:v>1</c:v></c:pt>', 3))


def test_metadonnees_incoherentes_refusees():
    with pytest.raises(E.ErreurObjet, match="incoh"):
        E._valeurs_litterales(noeud('<c:pt idx="99999"><c:v>1</c:v></c:pt>', 3))   # indice au-dela du nombre declare
    with pytest.raises(E.ErreurObjet):
        E._valeurs_litterales(noeud("", "abc"))                                     # nombre declare illisible
    with pytest.raises(E.ErreurObjet):
        E._valeurs_litterales(noeud('<c:pt idx="1"><c:v>1</c:v></c:pt><c:pt idx="1"><c:v>2</c:v></c:pt>', 3))   # indice en double


@dangereux
def test_nombre_declare_extremement_eleve_refuse_avant_allocation():
    tracemalloc.start()
    try:
        with pytest.raises(E.ErreurObjet):
            E._valeurs_litterales(noeud("", 2_000_000_000))
        _, pic = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert pic < 1_000_000, f"pic memoire {pic} octets : la validation doit preceder toute allocation"


@dangereux
def test_indice_excessif_sans_nombre_declare_refuse_avant_allocation():
    tracemalloc.start()
    try:
        with pytest.raises(E.ErreurObjet):
            E._valeurs_litterales(noeud('<c:pt idx="999999999"><c:v>1</c:v></c:pt>'))
        _, pic = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert pic < 1_000_000


@dangereux
def test_dimensions_plage_nommee_controlees_avant_lecture(tmp_path):
    import excel_synthetique as X
    from config import Settings
    racine = tmp_path / "recette"
    racine.mkdir()
    cel = {"A1": ("s", "Cat"), "B1": ("s", "H"), "A2": ("s", "x")}
    X.ecrire_classeur(racine / "N.xlsx", [{"name": "F", "cells": cel}], noms=[("Large", "F!$A$1:$ZZ$3", None, False)])
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(racine)}
    res = E.lire(reglages, {"chemin": "recette" + chr(92) + "N.xlsx"}, [{"type": "name", "name": "Large", "sheet": "F"}])["resultats"][0]
    assert not res["ok"] and "trop grand" in res["erreur"]
