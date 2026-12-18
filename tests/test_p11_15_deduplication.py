"""P11-15 : preuves SYNTHÉTIQUES séparées des contrats DataLoader existants."""
from copy import deepcopy
from itertools import permutations

import pytest

from trame import donnees
from trame.catalogue_deduplication import selectionner_representants


# Signature fictive, explicitement validée pour ce test seulement : ticker,
# champ, devise, fréquence, fournisseur, nature du rendement, unité, ajustement.
# Aucun de ces éléments n'est inféré d'une description ou du nom d'un univers.
PREUVE = ("ZZINDEX Index", "PX_LAST", "USD", "daily", "fournisseur_fictif",
          "price", "index_points", "unadjusted")


def serie(nom):
    return {"seriesId": donnees.identifiant(nom, "ZZINDEX Index", "PX_LAST"),
            "ticker": "ZZINDEX Index", "field": "PX_LAST", "description": "Indice fictif",
            "metadata": {"currency": None, "unit": None}, "samplePoints": []}


def selection(series, preuves, bornes):
    return selectionner_representants(
        series, equivalence=lambda s: preuves.get(s["seriesId"]),
        historique=lambda s: bornes.get(s["seriesId"]))


def test_fin_recente_prioritaire_sur_historique_long_sans_mutation():
    a, b = serie("ancien"), serie("recent")
    avant = deepcopy([a, b])
    retenues = selection([a, b], {s["seriesId"]: PREUVE for s in [a, b]}, {
        a["seriesId"]: ("1990-01-01", "2026-01-01"),
        b["seriesId"]: ("2020-01-01", "2026-01-02")})
    assert retenues == [b] and retenues[0] is b
    assert [a, b] == avant


@pytest.mark.parametrize("debut_b,gagnant", [("1990-01-01", "b"), ("2020-01-01", "a")])
def test_historique_long_puis_identifiant_deterministe(debut_b, gagnant):
    a, b = serie("a"), serie("b")
    preuves = {s["seriesId"]: PREUVE for s in [a, b]}
    bornes = {a["seriesId"]: ("2000-01-01", "2026-01-02"),
              b["seriesId"]: (debut_b, "2026-01-02")}
    for ordre in permutations([a, b]):
        assert selection(list(ordre), preuves, bornes) == [a if gagnant == "a" else b]


def test_egalite_complete_departage_par_identifiant_independant_de_l_ordre():
    series = [serie(n) for n in ["c", "b", "a"]]
    preuves = {s["seriesId"]: PREUVE for s in series}
    bornes = {s["seriesId"]: ("2000-01-01", "2026-01-02") for s in series}
    for ordre in permutations(series):
        assert selection(list(ordre), preuves, bornes) == [series[2]]


@pytest.mark.parametrize("position,valeur", [
    (1, "TOT_RETURN_INDEX_GROSS_DVDS"), (2, "EUR"), (3, "monthly"),
    (4, "autre_fournisseur"), (5, "total_return"), (6, "percent"), (7, "adjusted"),
])
def test_meme_ticker_avec_discriminants_differents_reste_distinct(position, valeur):
    a, b = serie("a"), serie("b")
    autre = list(PREUVE)
    autre[position] = valeur
    assert selection([a, b], {a["seriesId"]: PREUVE, b["seriesId"]: tuple(autre)},
                     {s["seriesId"]: ("2000-01-01", "2026-01-02") for s in [a, b]}) == [a, b]


@pytest.mark.parametrize("invalide", [None, (), ("",), (None,), "ticker_seul"])
def test_preuve_absente_ou_incomplete_conserve_la_serie(invalide):
    a, b = serie("a"), serie("b")
    bornes = {s["seriesId"]: ("2000-01-01", "2026-01-01") for s in [a, b]}
    assert selection([a, b], {a["seriesId"]: PREUVE, b["seriesId"]: invalide}, bornes) == [a, b]


@pytest.mark.parametrize("invalide", [None, (), (None, None), ("", ""),
    ("2026-02-30", "2026-03-01"), ("2026-02-01", "2026-01-01"),
    ("20000101", "20260101"), ("2000-01-01T00:00:00", "2026-01-01"),
])
def test_historique_vide_absent_ou_contradictoire_conserve_tout_le_groupe(invalide):
    a, b = serie("a"), serie("b")
    assert selection([a, b], {s["seriesId"]: PREUVE for s in [a, b]}, {
        a["seriesId"]: ("2000-01-01", "2026-01-01"), b["seriesId"]: invalide}) == [a, b]


def test_identifiants_dupliques_ou_absents_conserves():
    a = serie("a")
    for sid in [a["seriesId"], None, ""]:
        b = {**a, "seriesId": sid}
        assert selectionner_representants([a, b], equivalence=lambda s: PREUVE,
            historique=lambda s: ("2000-01-01", "2026-01-01")) == [a, b]


def test_liaison_masquee_resoluble_sans_reaffectation():
    a, b = serie("a"), serie("b")
    liaison = {"seriesId": a["seriesId"]}
    avant = deepcopy(liaison)
    assert selection([a, b], {s["seriesId"]: PREUVE for s in [a, b]}, {
        a["seriesId"]: ("2000-01-01", "2026-01-01"),
        b["seriesId"]: ("2000-01-01", "2026-01-02")}) == [b]
    appels = []

    def appel(chemin):
        appels.append(chemin)
        return {"dates": ["2026-01-01"], "tickers": [a["ticker"]], a["ticker"]: [123.0]}

    assert donnees.points(appel, liaison["seriesId"], 10, "brute") == [
        {"date": "2026-01-01", "value": 123.0}]
    assert appels == ["/universes/a/series?field=PX_LAST&tickers=ZZINDEX%20Index"]
    assert liaison == avant


def test_contrat_local_ambigu_inchange_aucune_lecture_de_series_et_cache_preserve():
    appels = []

    def appel(chemin):
        appels.append(chemin)
        if chemin == "/universes":
            return [{"universe": u, "in_store": True} for u in ["a", "b"]]
        if chemin == "/labels":
            return []
        if chemin.endswith("/members"):
            return [{"ticker": "ZZINDEX Index", "status": "active", "description": "Indice fictif",
                     "first_valid": "2000-01-01", "last_valid": "2026-01-01"}]
        if chemin.endswith("/quality?layer=raw"):
            return [{"field": "PX_LAST", "first_date": "2000-01-01", "last_date": "2026-01-01",
                     "frequency": "quotidienne", "missing_active": []}]
        raise AssertionError("Requête non autorisée : " + chemin)

    donnees.vider_cache()
    try:
        catalogue = donnees.catalogue(appel, 600)
        assert len(catalogue["series"]) == 2
        assert all(s["metadata"]["currency"] is None and s["metadata"]["unit"] is None
                   for s in catalogue["series"])
        assert len(appels) == 6
        assert donnees.catalogue(appel, 600) is catalogue and len(appels) == 6
    finally:
        donnees.vider_cache()


def test_liste_vide_et_groupes_independants_ordre_relatif_conserve():
    assert selection([], {}, {}) == []
    a, b, inconnu = serie("a"), serie("b"), serie("inconnu")
    bornes = {s["seriesId"]: ("2000-01-01", "2026-01-02") for s in [a, b]}
    assert selection([b, inconnu, a], {s["seriesId"]: PREUVE for s in [a, b]}, bornes) == [inconnu, a]
