"""Phase 9 (P9-07) — période enregistrée d'une série de graphique : parité contrats.js / trame/projets.py.

Arbitrage du 12/11 : évolution MINIMALE du contrat POC-2. La liaison « series » (sans performance) d'un graphique
peut porter une dateRule = début de l'historique (offset n ≥ 1, ytd, fixed) ; reference facultative = date de fin fixe
(absente = date du reporting), admise aussi avec fixed (période fixe, début ≤ fin) ; pas d'observation. Anciens projets
(sans dateRule) inchangés ; règles des cellules de tableau inchangées. Fixture synthétique poc2_complet.
"""
from __future__ import annotations

import copy

import pytest

from conftest import fixture
from trame import projets


def _base():
    """poc2_complet avec la liaison de la première série d'un graphique reliée à une série fictive."""
    p = fixture("poc2_complet.json")
    for slide in p["slides"]:
        for el in slide["elements"]:
            if el["kind"] != "chart" or not el["content"].get("series") or el["content"].get("chartType") == "scatter":
                continue
            bid = el["content"]["series"][0]["bindingId"]
            b = next(x for x in el["bindings"] if x["bindingId"] == bid)
            b.update(seriesId="fixture_fonds|ZZF01 XX|NAV", universeId="fixture_fonds")
            b.pop("performance", None)
            return p, bid
    raise AssertionError("poc2_complet sans série de graphique")


def _liaison(p, binding_id):
    return next(b for s in p["slides"] for e in s["elements"] for b in e["bindings"] if b["bindingId"] == binding_id)


def _regle(regle, **autres):
    def appliquer(p, bid):
        b = _liaison(p, bid)
        b["dateRule"] = regle
        b.update(autres)
    return appliquer


def _non_reliee(p, bid):
    _liaison(p, bid).update(seriesId=None, universeId=None, dateRule={"kind": "offset", "n": 3, "unit": "years"})


CAS = [
    ("ancien projet sans période", lambda p, b: None, True),
    ("3 ans avant le reporting", _regle({"kind": "offset", "n": 3, "unit": "years"}), True),
    ("6 mois", _regle({"kind": "offset", "n": 6, "unit": "months"}), True),
    ("15 jours", _regle({"kind": "offset", "n": 15, "unit": "days"}), True),
    ("YTD", _regle({"kind": "ytd"}), True),
    ("début fixe, fin = reporting", _regle({"kind": "fixed", "date": "2024-01-31"}), True),
    ("période fixe (début et fin)", _regle({"kind": "fixed", "date": "2024-01-31", "reference": "2025-12-31"}), True),
    ("période fixe d'un jour", _regle({"kind": "fixed", "date": "2025-12-31", "reference": "2025-12-31"}), True),
    ("durée relative à une fin fixe", _regle({"kind": "offset", "n": 2, "unit": "years", "reference": "2025-12-31"}), True),
    ("YTD à fin fixe", _regle({"kind": "ytd", "reference": "2025-06-30"}), True),
    ("dateRule null", _regle(None), True),
    ("début postérieur à la fin", _regle({"kind": "fixed", "date": "2026-01-31", "reference": "2025-12-31"}), False),
    ("durée nulle", _regle({"kind": "offset", "n": 0, "unit": "months"}), False),
    ("durée négative", _regle({"kind": "offset", "n": -1, "unit": "months"}), False),
    ("durée décimale", _regle({"kind": "offset", "n": 1.5, "unit": "years"}), False),
    ("unité inconnue", _regle({"kind": "offset", "n": 3, "unit": "quarters"}), False),
    ("report (pas une période)", _regle({"kind": "report"}), False),
    ("latest (pas une période)", _regle({"kind": "latest"}), False),
    ("kind inconnu", _regle({"kind": "max"}), False),
    ("clé en trop", _regle({"kind": "ytd", "n": 1}), False),
    ("fin invalide", _regle({"kind": "ytd", "reference": "2025-02-30"}), False),
    ("début invalide", _regle({"kind": "fixed", "date": "31/01/2024"}), False),
    ("observation interdite", _regle({"kind": "offset", "n": 1, "unit": "years"}, observation={"requested": "2026-08-31", "observed": "2026-08-31"}), False),
    ("liaison non reliée", _non_reliee, False),
]


@pytest.mark.parametrize("nom,modifier,valide", CAS, ids=[c[0] for c in CAS])
def test_parite_python_js_periode_graphique(contrat, nom, modifier, valide):
    p, bid = _base()
    modifier(p, bid)
    js = contrat.evaluate("p => DeckMaker.utils.validateProject(p)", copy.deepcopy(p))
    py = projets.erreurs(copy.deepcopy(p))
    assert js["ok"] is valide, (nom, js["errors"])
    assert (not py) is valide, (nom, py)
    if not valide:   # mêmes motifs des deux côtés (texte identique)
        assert any("liaison " + bid in e for e in js["errors"]) and any("liaison " + bid in e for e in py), (js["errors"], py)


def test_regles_des_cellules_inchangees():
    """Côté Python seul : une cellule de tableau garde ses règles (report, latest, fixed sans reference)."""
    p = fixture("poc2_complet.json")
    for slide in p["slides"]:
        for el in slide["elements"]:
            if el["kind"] == "table":
                for b in el["bindings"]:
                    if b["role"] == "cell":
                        b.update(seriesId="fixture_taux|ZZTX10 XX|YIELD", universeId="fixture_taux", dateRule={"kind": "report"})
                        assert not projets.erreurs(copy.deepcopy(p))
                        b["dateRule"] = {"kind": "fixed", "date": "2026-06-30", "reference": "2026-06-30"}
                        assert projets.erreurs(copy.deepcopy(p))   # référence toujours interdite sur fixed pour une cellule
                        return
    pytest.skip("poc2_complet sans cellule reliable")
