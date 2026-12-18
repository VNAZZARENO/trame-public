"""Phase 5 (TASK 17) — dates des automatisations de cellules : parité contrats.js / trame/projets.py.

Champs optionnels : project.reportingDate, binding.dateRule, binding.observation. Chaque cas est validé par les
deux côtés (Edge sans fenêtre pour contrats.js) : mêmes acceptations, mêmes refus. Fixture synthétique poc2_complet.
"""
from __future__ import annotations

import copy

import pytest

from conftest import fixture
from trame import projets


def _base():
    """poc2_complet avec une liaison de cellule de tableau reliée à une série fictive."""
    p = fixture("poc2_complet.json")
    for slide in p["slides"]:
        for el in slide["elements"]:
            if el["kind"] != "table":
                continue
            for b in el["bindings"]:
                if b["role"] == "cell":
                    b.update(seriesId="fixture_taux|ZZTX10 XX|YIELD", universeId="fixture_taux")
                    return p, b["bindingId"]
    raise AssertionError("poc2_complet sans liaison de cellule de tableau")


def _liaison(p, binding_id):
    return next(b for s in p["slides"] for e in s["elements"] for b in e["bindings"] if b["bindingId"] == binding_id)


def _regle(regle, observation=None):
    def appliquer(p, bid):
        b = _liaison(p, bid)
        b["dateRule"] = regle
        if observation is not None:
            b["observation"] = observation
    return appliquer


def _non_reliee(p, bid):
    _liaison(p, bid).update(seriesId=None, universeId=None, dateRule={"kind": "report"})


def _role_serie(p, bid):
    _liaison(p, bid).update(role="series", dateRule={"kind": "report"})


def _observation_seule(p, bid):
    _liaison(p, bid)["observation"] = {"requested": "2026-08-31", "observed": "2026-08-31"}


def _reporting(valeur):
    def appliquer(p, bid):
        p["reportingDate"] = valeur
    return appliquer


OBS = {"requested": "2026-08-31", "observed": "2026-08-28"}
CAS = [
    ("aucun champ (ancien projet)", lambda p, b: None, True),
    ("reportingDate valide", _reporting("2026-08-31"), True),
    ("reportingDate null", _reporting(None), True),
    ("reportingDate 29/02 bissextile", _reporting("2024-02-29"), True),
    ("reportingDate 29/02 non bissextile", _reporting("2026-02-29"), False),
    ("reportingDate format FR", _reporting("31/08/2026"), False),
    ("reportingDate an 0000", _reporting("0000-01-01"), False),
    ("reportingDate nombre", _reporting(20260831), False),
    ("reportingDate avec heure", _reporting("2026-08-31T00:00"), False),
    ("report", _regle({"kind": "report"}), True),
    ("latest", _regle({"kind": "latest"}), True),
    ("ytd", _regle({"kind": "ytd"}), True),
    ("fixed", _regle({"kind": "fixed", "date": "2026-06-30"}), True),
    ("fixed date invalide", _regle({"kind": "fixed", "date": "2026-06-31"}), False),
    ("fixed sans date", _regle({"kind": "fixed"}), False),
    ("offset 5 jours", _regle({"kind": "offset", "n": 5, "unit": "days"}), True),
    ("offset 0 mois", _regle({"kind": "offset", "n": 0, "unit": "months"}), True),
    ("offset 10000 ans", _regle({"kind": "offset", "n": 10000, "unit": "years"}), True),
    ("offset n flottant entier", _regle({"kind": "offset", "n": 3.0, "unit": "months"}), True),
    ("offset n décimal", _regle({"kind": "offset", "n": 1.5, "unit": "months"}), False),
    ("offset n négatif", _regle({"kind": "offset", "n": -1, "unit": "days"}), False),
    ("offset n vide (champ vide)", _regle({"kind": "offset", "n": "", "unit": "days"}), False),
    ("offset n chaîne", _regle({"kind": "offset", "n": "5", "unit": "days"}), False),
    ("offset n null", _regle({"kind": "offset", "n": None, "unit": "days"}), False),
    ("offset n booléen", _regle({"kind": "offset", "n": True, "unit": "days"}), False),
    ("offset n trop grand", _regle({"kind": "offset", "n": 10001, "unit": "days"}), False),
    ("offset unité séances", _regle({"kind": "offset", "n": 5, "unit": "sessions"}), False),
    ("offset sans unité", _regle({"kind": "offset", "n": 5}), False),
    ("clé en trop", _regle({"kind": "report", "n": 0}), False),
    ("kind inconnu", _regle({"kind": "monthend"}), False),
    ("kind liste", _regle({"kind": ["report"]}), False),
    ("dateRule chaîne", _regle("report"), False),
    ("dateRule null", _regle(None), True),
    ("dateRule sur liaison non reliée", _non_reliee, False),
    ("dateRule sur liaison de série", _role_serie, False),
    ("référence fixe sur offset", _regle({"kind": "offset", "n": 3, "unit": "months", "reference": "2026-06-30"}), True),
    ("référence fixe sur report", _regle({"kind": "report", "reference": "2026-06-30"}), True),
    ("référence fixe sur latest", _regle({"kind": "latest", "reference": "2026-06-30"}), True),
    ("référence fixe sur ytd", _regle({"kind": "ytd", "reference": "2026-06-30"}), True),
    ("référence interdite sur fixed", _regle({"kind": "fixed", "date": "2026-06-30", "reference": "2026-06-30"}), False),
    ("référence null", _regle({"kind": "report", "reference": None}), False),
    ("référence invalide", _regle({"kind": "offset", "n": 1, "unit": "days", "reference": "2026-02-30"}), False),
    ("référence format FR", _regle({"kind": "report", "reference": "30/06/2026"}), False),
    ("observation valide", _regle({"kind": "report"}, OBS), True),
    ("observation égale", _regle({"kind": "report"}, {"requested": "2026-08-31", "observed": "2026-08-31"}), True),
    ("observation postérieure (look-ahead)", _regle({"kind": "report"}, {"requested": "2026-08-28", "observed": "2026-08-31"}), False),
    ("observation sans dateRule", _observation_seule, False),
    ("observation incomplète", _regle({"kind": "report"}, {"requested": "2026-08-31"}), False),
    ("observation clé en trop", _regle({"kind": "report"}, {**OBS, "value": 1}), False),
    ("observation date invalide", _regle({"kind": "report"}, {"requested": "2026-13-01", "observed": "2026-08-28"}), False),
]


@pytest.mark.parametrize("nom,modifier,valide", CAS, ids=[c[0] for c in CAS])
def test_parite_python_js(contrat, nom, modifier, valide):
    p, bid = _base()
    modifier(p, bid)
    js = contrat.evaluate("p => DeckMaker.utils.validateProject(p)", copy.deepcopy(p))
    py = projets.erreurs(copy.deepcopy(p))
    assert js["ok"] is valide, (nom, js["errors"])
    assert (not py) is valide, (nom, py)
