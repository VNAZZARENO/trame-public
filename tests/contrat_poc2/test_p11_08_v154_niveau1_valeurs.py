"""P11-08 PATCH V154 (D4) — dépendance serveur « level-return-1 » à project.reportingDate et valeurs financières à ancre identique.

Partie A (Python, validation serveur `trame.calculations.errors`) : un level-return-1 reste valide tant que sa borne de fin est cohérente avec
`project.reportingDate` + sa règle (ancien PIT manuel sans marqueur, projet « jamais actualisé », dernière actualisation complète antérieure au
PIT du jour) ; un level-return-2 porte sa PROPRE ancre : indépendant de reportingDate et de la date du jour ; date fixe indépendante de tout PIT.
Partie B (vrai moteur JS, fonction pure `DeckMaker.periodPerformance.resolve`) : valeurs attendues CODÉES EN DUR, rejouées sur V150, V152 et V154
(`preuves/comparaison_financiere`) : la migration du PIT ne change aucune valeur à ancre identique ; aucune observation postérieure à la date
demandée n'est utilisée (points futurs présents dans la fixture)."""
import copy

import pytest
from test_p7_batch10a_finance import engine  # noqa: F401

from trame.calculations import errors


def niveau1(requise="2026-08-31", regle=None, reporting="2026-08-31", **modif):
    """Performance 1M level-return-1 (début 31/07 = 100, fin = `requise` = 110) ; reportingDate = ancien PIT manuel / date de dernière actualisation."""
    p = {"calculationContract": "trame-calc-1", "reportingDate": reporting, "slides": [{"elements": [{
        "kind": "table", "content": {"rows": [{"cells": {"c1": {"value": 0.1, "bindingId": None, "formula": {
            "expr": "=PERF(110;100)", "dialect": "trame-fr-1", "state": "valid", "error": None, "signature": "v1:0123abcd"}}}}]},
        "style": {"format": {"kind": "percent", "percentBasis": "fraction"}}, "bindings": [{
            "role": "cell", "seriesId": "fixture|SYNTHETIC|NAV", "dateRule": regle or {"kind": "report"},
            "observation": {"requested": requise, "observed": requise}, "performance": {
                "version": "level-return-1", "period": "1M", "maxAgeDays": 7,
                "source": {"kind": "nav_level", "currency": "UNKNOWN", "distributions": "unknown", "sameSeries": True},
                "start": {"requested": "2026-07-31", "observed": "2026-07-31", "value": 100},
                "end": {"requested": requise, "observed": requise, "value": 110}}}]}]}]}
    p.update(modif)
    return p


def niveau2(anchor="2026-01-05", reporting=None, **modif):
    """Performance 5J level-return-2 : ancre ENREGISTRÉE (indépendante de reportingDate)."""
    p = {"calculationContract": "trame-calc-1", "reportingDate": reporting, "slides": [{"elements": [{
        "kind": "table", "content": {"rows": [{"cells": {"c1": {"value": 0.1, "bindingId": None, "formula": {
            "expr": "=PERF(110;100)", "dialect": "trame-fr-1", "state": "valid", "error": None, "signature": "v1:0123abcd"}}}}]},
        "style": {"format": {"kind": "percent", "percentBasis": "fraction"}}, "bindings": [{
            "role": "cell", "seriesId": "fixture|SYNTHETIC|IDX", "dateRule": {"kind": "report"},
            "observation": {"requested": anchor, "observed": anchor}, "performance": {
                "version": "level-return-2", "startRule": {"kind": "offset", "n": 5, "unit": "days"}, "maxAgeDays": 7, "anchor": anchor,
                "source": {"kind": "price_level", "currency": "UNKNOWN", "distributions": "unknown", "sameSeries": True},
                "start": {"requested": "2025-12-31", "observed": "2025-12-31", "value": 100},
                "end": {"requested": anchor, "observed": anchor, "value": 110}}}]}]}]}
    p.update(modif)
    return p


def test_a_ancien_pit_manuel_sans_marqueur_reste_valide():
    assert errors(niveau1()) == []                                     # reportingDate manuelle = fin enregistrée, aucun marqueur pitContract


def test_a_derniere_actualisation_anterieure_au_pit_du_jour_reste_valide():
    p = niveau1(requise="2026-11-30", reporting="2026-11-30", pitContract="trame-pit-1")
    p["slides"][0]["elements"][0]["bindings"][0]["performance"]["start"] = {"requested": "2026-10-31", "observed": "2026-10-31", "value": 100}
    assert errors(p) == []                                             # le serveur ne lit JAMAIS la date du jour : l'ancre est celle de l'opération


def test_a_level1_non_coherent_avec_reportingDate_est_refuse():
    assert errors(niveau1(reporting="2026-08-30"))                     # contrat historique inchangé : refus (donnée incohérente), pas d'écriture silencieuse


def test_a_projet_jamais_actualise_sans_date():
    assert errors(niveau1(reporting=None))                             # level-return-1 sans date de référence : refus (inchangé depuis V150)


def test_a_level2_porte_sa_propre_ancre_independante_de_reportingDate():
    for reporting in (None, "2026-08-31", "2026-12-01", "1999-01-01"):
        assert errors(niveau2(reporting=reporting)) == [], reporting   # ancre enregistrée : ni reportingDate ni marqueur ne comptent
    assert errors(niveau2(reporting="2026-12-01", pitContract="trame-pit-1")) == []


def test_a_actualisation_traversant_minuit_ancre_de_l_operation_conservee():
    # opération ancrée le 01/12 (dernière actualisation complète le 01/12), validée le 02/12 : la borne de fin reste celle de l'ancre
    p = niveau2(anchor="2026-12-01", reporting="2026-12-01", pitContract="trame-pit-1")
    p["slides"][0]["elements"][0]["bindings"][0]["performance"]["start"] = {"requested": "2026-11-26", "observed": "2026-11-26", "value": 100}
    assert errors(p) == []
    q = copy.deepcopy(p)
    q["slides"][0]["elements"][0]["bindings"][0]["performance"]["end"]["requested"] = "2026-12-02"     # jamais la date « courante » au milieu d'un calcul
    assert errors(q)


def test_a_performance_a_date_fixe_independante_du_pit():
    p = niveau2(anchor="2026-09-30", reporting="2026-12-01")
    b = p["slides"][0]["elements"][0]["bindings"][0]
    b["dateRule"] = {"kind": "fixed", "date": "2026-09-30"}
    b["performance"]["startRule"] = {"kind": "fixed", "date": "2026-09-25"}
    b["performance"]["start"] = {"requested": "2026-09-25", "observed": "2026-09-25", "value": 100}
    assert errors(p) == []


# ------------------------------------------------------------------ Partie B : valeurs financières à ancre identique (JS pur)

@pytest.fixture(scope="module")
def moteur(engine):
    for nom in ("table-data", "date-selection", "period-performance"):
        engine.add_script_tag(url=f"/static/js/atelier/{nom}.js")
    engine.evaluate("window.TRAME_PARIS_TODAY = '2026-12-01'")
    return engine


POINTS = [{"date": d, "value": v} for d, v in [
    ("2025-12-31", 90.0), ("2026-06-30", 95.0), ("2026-09-25", 96.0), ("2026-09-30", 100.0), ("2026-10-31", 100.0), ("2026-11-30", 110.0),
    ("2026-12-02", 200.0), ("2027-01-15", 300.0)]]                                          # 12/02 et 2027 = FUTUR de l'ancre 01/12

RESOLVE = """([binding, ancre]) => { window.TRAME_PARIS_TODAY = ancre; const r = DeckMaker.periodPerformance.resolve(binding, %s, ancre, null);
  return r.error ? { error: r.error } : { value: r.value, requested: r.requested, observed: r.observed, start: r.performance.start, end: r.performance.end }; }""" % str(POINTS).replace("'", '"')


def lien(regle_fin, regle_debut):
    return {"role": "cell", "seriesId": "syn|X|NAV", "dateRule": regle_fin, "performance": {
        "version": "level-return-2", "startRule": regle_debut, "maxAgeDays": 7,
        "source": {"kind": "price_level", "currency": "UNKNOWN", "distributions": "unknown", "sameSeries": True}}}


CAS = [
    ("1M relatif", lien({"kind": "report"}, {"kind": "offset", "n": 1, "unit": "months"}), "2026-12-01", 110.0 / 100.0 - 1, "2026-12-01", "2026-11-30", "2026-11-01", "2026-10-31"),
    ("YTD relatif", lien({"kind": "report"}, {"kind": "ytd"}), "2026-12-01", 110.0 / 90.0 - 1, "2026-12-01", "2026-11-30", "2025-12-31", "2025-12-31"),
    ("dates fixes", lien({"kind": "fixed", "date": "2026-09-30"}, {"kind": "fixed", "date": "2026-06-30"}), "2026-12-01", 100.0 / 95.0 - 1, "2026-09-30", "2026-09-30", "2026-06-30", "2026-06-30"),
    ("dates fixes, autre PIT", lien({"kind": "fixed", "date": "2026-09-30"}, {"kind": "fixed", "date": "2026-06-30"}), "2027-02-01", 100.0 / 95.0 - 1, "2026-09-30", "2026-09-30", "2026-06-30", "2026-06-30"),
    ("1M, ancre au 02/12 (lendemain)", lien({"kind": "report"}, {"kind": "offset", "n": 1, "unit": "months"}), "2026-12-02", 200.0 / 100.0 - 1, "2026-12-02", "2026-12-02", "2026-11-02", "2026-10-31"),
]


@pytest.mark.parametrize("nom,binding,ancre,attendu,req_fin,obs_fin,req_debut,obs_debut", CAS, ids=[c[0] for c in CAS])
def test_b_valeurs_identiques_a_ancre_identique_sans_look_ahead(moteur, nom, binding, ancre, attendu, req_fin, obs_fin, req_debut, obs_debut):
    r = moteur.evaluate(RESOLVE, [binding, ancre])
    assert "error" not in r, r
    assert r["value"] == pytest.approx(attendu, rel=1e-12), r
    assert (r["requested"], r["observed"]) == (req_fin, obs_fin)
    assert r["end"]["observed"] <= r["end"]["requested"] <= ancre                          # jamais une observation / une date postérieure à l'ancre
    assert r["start"]["requested"] == req_debut and r["start"]["observed"] == obs_debut
