"""P12-22 — suite permanente de robustesse des tableaux (moteur réel, sans navigateur) et parité rendu / export.

Lance tests/p12_22_robustesse_tableaux.js (Node fourni par Playwright) : tests discriminants des deux bugs critiques,
scénarios combinés déterministes et séquences pseudo-aléatoires à graines fixes, invariants après chaque opération.
Graines et nombre d'opérations réglables : P12_22_GRAINES=1-40, P12_22_OPS=160 (défauts). Traces d'échec : P12_22_TRACES.
Puis vérifie que la règle de compaction de l'export (export_tableaux.ajustement) reste identique au rendu (rowLayout).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from trame import export_tableaux as X  # noqa: E402


def _node():
    try:
        import playwright
    except ImportError:   # pragma: no cover
        pytest.skip("Playwright (et son Node) indisponible")
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    if not node.exists():   # pragma: no cover
        pytest.skip("Node de Playwright introuvable")
    return node


def test_suite_moteur_robustesse(tmp_path):
    traces = os.environ.get("P12_22_TRACES", str(tmp_path / "traces"))
    r = subprocess.run([str(_node()), str(RACINE / "tests" / "p12_22_robustesse_tableaux.js"), str(RACINE), traces,
                        "--graines=" + os.environ.get("P12_22_GRAINES", "1-40"), "--ops=" + os.environ.get("P12_22_OPS", "160")],
                       capture_output=True, text=True, encoding="utf-8", timeout=600)
    print(r.stdout)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]
    assert "ÉCHEC" not in r.stdout


def _tableau(lignes, cadre, hauteurs=None, police=11, bordure=True):
    cols = [{"columnKey": f"c{i + 1}", "header": ""} for i in range(3)]
    el = {"kind": "table", "layout": {"x": .1, "y": .1, "width": .5, "height": cadre / 540, "rotation": 0},
          "content": {"columns": cols, "rows": [{"rowKey": f"r{i + 1}", "cells": {c["columnKey"]: {"value": "abc" if i == 0 else "", "bindingId": None} for c in cols}} for i in range(lignes)]},
          "style": {"fontSizePt": police, "columnStyles": {c["columnKey"]: {"align": "left", "widthRatio": None, "format": {"kind": "text", "decimals": 0, "currency": None}} for c in cols},
                    "border": {"widthPt": .75, "dash": "solid", "inner": "all", "outer": True} if bordure else None}}
    if hauteurs:
        el["style"]["rowStyles"] = {f"r{i + 1}": {"heightPt": h} for i, h in enumerate(hauteurs)}
    return el


# Cas : (description, élément, cadre intérieur en pt)
CAS = [
    ("hauteurs imposées dépassant le cadre de 0,05 pt (bug n° 1)", _tableau(5, 202.31, [40.3125 + .01] * 5), 202.31 - .75),
    ("hauteurs imposées dépassant le cadre de 0,0001 pt", _tableau(5, 202.31, [40.3125] * 4 + [40.3126]), 201.5625),
    ("hauteurs imposées dépassant de 8 pt (débordement visible)", _tableau(4, 150, [40] * 4), 150 - .75),
    ("lignes automatiques, cadre confortable", _tableau(4, 162), 162 - .75),
    ("lignes automatiques, cadre juste (marges compactées)", _tableau(4, 66), 66 - .75),
    ("lignes automatiques, cadre minuscule (polices réduites)", _tableau(6, 20), 20 - .75),
    ("mixte : une ligne imposée trop haute + lignes automatiques", _tableau(3, 60, [55, None, None][:1]), 60 - .75),
    ("sans quadrillage, imposées exactes", _tableau(3, 120, [40, 40, 40], bordure=False), 120),
    ("police 24 pt dans un cadre bas", _tableau(3, 50, None, 24), 50 - .75),
]


def test_export_ne_reduit_pas_une_police_inutilement():
    nom, el, cadre = CAS[0]
    a = X.ajustement(el, cadre)
    assert a["k"] == 1 and a["pad"] == X.MARGE, (nom, a)
    a = X.ajustement(el, cadre, [100, 100, 100])
    assert a["k"] == 1, ("avec largeurs", a)
    assert X.taille_ajustee(11, a["k"]) == 11


def test_export_compaction_legitime_conservee():
    _, el, cadre = CAS[5]
    assert X.ajustement(el, cadre)["k"] < 1, "cadre minuscule : la police doit être réduite (P8-10B)"
    _, el, cadre = CAS[4]
    a = X.ajustement(el, cadre)
    assert a["pad"] < X.MARGE and a["k"] == 1, a


def test_parite_rendu_export(tmp_path):
    f = tmp_path / "cas.json"
    f.write_text(json.dumps([{"element": el, "cadrePt": cadre} for _, el, cadre in CAS]), encoding="utf-8")
    r = subprocess.run([str(_node()), str(RACINE / "tests" / "p12_22_parite_compaction.js"), str(RACINE), str(f)], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr
    js = json.loads(r.stdout)
    for (nom, el, cadre), j in zip(CAS, js):
        p = X.ajustement(el, cadre)
        assert (p["pad"], p["hx"], p["k"], p["deborde"]) == (j["pad"], j["hx"], j["k"], j["overflow"]), (nom, p, j)
