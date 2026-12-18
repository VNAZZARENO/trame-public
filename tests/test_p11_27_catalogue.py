"""P11-27 : synchronisation de métadonnées synthétiques, aucun réseau."""
from copy import deepcopy

import pytest

from trame import donnees


class Source:
    def __init__(self):
        self.fail = False
        self.failed_universes = set()
        self.empty = set()
        self.ids = ["a", "b"]
        self.calls = []

    def __call__(self, path):
        self.calls.append(path)
        if self.fail:
            raise ConnectionError("Panne synthétique")
        if path == "/universes":
            return [{"universe": u, "name": "Global macro" if u == "a" else "Univers nouveau fictif", "in_store": True} for u in self.ids]
        if path == "/labels":
            return []
        uid = path.split("/")[2]
        if uid in self.failed_universes:
            raise ConnectionError("Univers indisponible synthétique")
        if path.endswith("/members"):
            return [] if uid in self.empty else [{"ticker": "ZZINDEX Index", "status": "active", "name": "Indice fictif", "first_valid": "2000-01-01", "last_valid": "2026-01-01"}]
        if path.endswith("/quality?layer=raw"):
            return [{"field": "PX_LAST", "first_date": "2000-01-01", "last_date": "2026-01-01", "frequency": "quotidienne", "missing_active": []}]
        raise AssertionError("Historique interdit : " + path)


@pytest.fixture(autouse=True)
def cache_vide():
    donnees.vider_cache()
    yield
    donnees.vider_cache()


def test_cache_sans_relecture_et_actualisation_explicite():
    src = Source()
    first = donnees.catalogue(src, 600)
    assert len(first["series"]) == 2  # même ticker/champ, univers différents : P11-15 inactive
    assert first["sync"]["status"] == "ready"
    assert len(src.calls) == 6
    for _ in range(5):
        assert donnees.catalogue(src, 600) is first
    assert len(src.calls) == 6
    donnees.catalogue(src, 600, True)
    assert len(src.calls) == 12


def test_panne_conserve_catalogue_et_etat_explicite_sans_muter_snapshot():
    src = Source()
    first = donnees.catalogue(src, 600)
    before = deepcopy(first)
    src.fail = True
    stale = donnees.catalogue(src, 600, True)
    assert first == before
    assert stale["series"] == first["series"] and stale["universes"] == first["universes"]
    assert stale["sync"]["status"] == "stale" and "Panne" in stale["sync"]["error"]
    assert donnees.catalogue(src, 600)["sync"]["status"] == "stale"
    src.fail = False
    assert donnees.catalogue(src, 600, True)["sync"]["status"] == "ready"


def test_panne_initiale_ne_fabrique_pas_un_catalogue_vide():
    src = Source()
    src.fail = True
    with pytest.raises(ConnectionError):
        donnees.catalogue(src, 600)


def test_synchronisation_partielle_conserve_ancien_univers_et_series():
    src = Source()
    first = donnees.catalogue(src, 600)
    src.failed_universes.add("a")
    partial = donnees.catalogue(src, 600, True)
    assert partial["sync"]["status"] == "partial"
    assert partial["series"] == [first["series"][1], first["series"][0]]
    assert partial["universes"][0]["catalogueStatus"] == "error"
    assert partial["universes"][0]["seriesCount"] == 1
    assert partial["sync"]["lastSuccessAt"] == first["sync"]["lastSuccessAt"]


def test_univers_indisponible_initialement_reste_signale():
    src = Source()
    src.failed_universes.add("a")
    partial = donnees.catalogue(src, 600)
    assert partial["universes"][0]["catalogueStatus"] == "error"
    assert partial["sync"]["status"] == "partial" and partial["sync"]["lastSuccessAt"] is None
    assert len(partial["universes"]) == 2


def test_vide_confirme_puis_reapparition_et_arrivee_univers():
    src = Source()
    donnees.catalogue(src, 600)
    src.empty.add("a")
    empty = donnees.catalogue(src, 600, True)
    assert empty["universes"][0]["catalogueStatus"] == "ready" and empty["universes"][0]["seriesCount"] == 0
    assert [s["universeId"] for s in empty["series"]] == ["b"]
    src.empty.clear()
    src.ids.append("nouveau")
    refreshed = donnees.catalogue(src, 600, True)
    assert {s["universeId"] for s in refreshed["series"]} == {"a", "b", "nouveau"}


def test_configuration_poc_et_regles_explicites_sans_series_fictives():
    config = donnees.classification()
    assert [c["name"] for c in config["categories"]] == ["Actions", "Obligations et crédit", "Macroéconomie", "Produits dérivés", "Acme AM", "Recherche quantitative", "Non classés"]
    valid = {c["id"] + "/" + s[0] for c in config["categories"] for s in c["subs"]}
    assert all(p in valid for r in config["universeRules"] for p in r["paths"])
    assert config["seriesRules"] == []  # Les affectations des séries du POC sont fictives.
    src = Source()
    catalog = donnees.catalogue(src, 600)
    for s in catalog["series"]:
        assert donnees.decouper(s["seriesId"]) == (s["universeId"], s["ticker"], s["field"])
        assert s["metadata"]["currency"] is None and s["metadata"]["unit"] is None
