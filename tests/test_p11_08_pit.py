"""P11-08 — PIT automatique, côté serveur : horloge Europe/Paris (UTC ≠ Paris, minuit, changements d'heure, décembre → janvier),
dates demandées (fins de mois, bissextile, mois calendaires ≠ 30 jours, week-end, YTD), ancre unique d'une transaction,
métadonnée « dernière actualisation complète » (ancienne date manuelle jamais prise pour une preuve), liste des automatisations
à actualiser (dates fixes indépendantes, aucune observation future). Horloge déterministe injectée ; données synthétiques."""
from __future__ import annotations

import copy
from datetime import datetime

import pytest

from trame import regles_dates, pit


class _Horloge(datetime):
    instant = "2026-01-01T00:00:00+00:00"

    @classmethod
    def now(cls, tz=None):
        return datetime.fromisoformat(cls.instant).astimezone(tz)


@pytest.fixture
def paris(monkeypatch):
    """Fixe l'instant UTC ; date_paris() lit la VRAIE conversion Europe/Paris (zoneinfo)."""
    monkeypatch.setattr(regles_dates, "datetime", _Horloge)

    def regler(utc):
        _Horloge.instant = utc + ("+00:00" if "+" not in utc and not utc.endswith("Z") else "")
        return regles_dates.date_paris()
    return regler


# --- horloge Europe/Paris -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("utc,attendu", [
    ("2026-11-30T23:30:00", "2026-12-01"),      # UTC = 30/11, Paris = 01/12 00:30 (hiver)
    ("2026-06-30T22:30:00", "2026-07-01"),      # UTC = 30/06, Paris = 01/07 00:30 (été, UTC+2)
    ("2026-12-31T23:30:00", "2027-01-01"),      # décembre → janvier
    ("2026-11-30T22:59:00", "2026-11-30"),      # 23:59 à Paris : encore la veille
    ("2026-11-30T23:00:00", "2026-12-01"),      # minuit pile à Paris
    # passage à l'heure d'été (dimanche 29/03/2026, 02:00 → 03:00)
    ("2026-03-28T23:30:00", "2026-03-29"), ("2026-03-29T00:30:00", "2026-03-29"), ("2026-03-29T21:59:00", "2026-03-29"), ("2026-03-29T22:00:00", "2026-03-30"),
    # passage à l'heure d'hiver (dimanche 25/10/2026, 03:00 → 02:00) : la date civile ne saute ni ne recule
    ("2026-10-24T22:30:00", "2026-10-25"), ("2026-10-25T00:30:00", "2026-10-25"), ("2026-10-25T01:30:00", "2026-10-25"),
    ("2026-10-25T22:59:00", "2026-10-25"), ("2026-10-25T23:00:00", "2026-10-26"),
    ("2028-02-28T23:30:00", "2028-02-29"),      # année bissextile
])
def test_date_paris_est_la_date_civile_europe_paris(paris, utc, attendu):
    assert paris(utc) == attendu


def test_ancre_unique_d_une_transaction_malgre_minuit(paris):
    assert paris("2026-11-30T22:30:00") == "2026-11-30"
    with regles_dates.ancre_transaction(regles_dates.date_paris()):
        assert paris("2026-11-30T23:30:00") == "2026-11-30"                 # minuit est passé à Paris, l'ancre de l'opération reste
        assert regles_dates.date_demandee({"kind": "report"})["date"] == "2026-11-30"
    assert regles_dates.date_paris() == "2026-12-01"                            # hors transaction : la date courante


# --- dates demandées : calendrier réel, jamais 30 jours ---------------------------------------------------------------
@pytest.mark.parametrize("regle,ancre,attendu", [
    ({"kind": "report"}, "2026-11-29", "2026-11-29"),                          # dimanche : le PIT est le dimanche
    ({"kind": "ytd"}, "2027-01-01", "2026-12-31"),                            # changement d'année
    ({"kind": "ytd"}, "2026-12-31", "2025-12-31"),
    ({"kind": "offset", "n": 1, "unit": "months"}, "2026-03-31", "2026-02-28"),   # fin de mois conservée (≠ 30 jours : 01/03)
    ({"kind": "offset", "n": 1, "unit": "months"}, "2028-03-31", "2028-02-29"),   # bissextile
    ({"kind": "offset", "n": 1, "unit": "years"}, "2028-02-29", "2027-02-28"),
    ({"kind": "offset", "n": 1, "unit": "months"}, "2026-01-31", "2025-12-31"),   # franchissement d'année
    ({"kind": "offset", "n": 12, "unit": "months"}, "2026-03-31", "2025-03-31"),
    ({"kind": "offset", "n": 7, "unit": "days"}, "2026-03-03", "2026-02-24"),
    ({"kind": "offset", "n": 4, "unit": "days"}, "2026-03-01", "2026-02-25"),
])
def test_date_demandee_calendaire(regle, ancre, attendu):
    assert regles_dates.date_demandee(regle, ancre)["date"] == attendu


def test_date_fixe_independante_du_pit_et_jamais_dans_le_futur():
    assert regles_dates.date_demandee({"kind": "fixed", "date": "2026-09-30"}, "2026-12-01")["date"] == "2026-09-30"
    assert regles_dates.date_demandee({"kind": "fixed", "date": "2026-09-30"}, "2027-06-15")["date"] == "2026-09-30"
    assert "error" in regles_dates.date_demandee({"kind": "fixed", "date": "2026-12-02"}, "2026-12-01")      # pas de date précise postérieure
    assert regles_dates.date_demandee({"kind": "report", "reference": "2026-09-30"}, "2026-12-01")["date"] == "2026-12-01"   # ancienne référence manuelle : ignorée


# --- métadonnée de dernière actualisation et automatisations à actualiser ---------------------------------------------
def lien(rid="b1", regle=None, requise="2026-11-30", **extra):
    return {"bindingId": rid, "role": "cell", "label": "Perf " + rid, "seriesId": "fixture_fonds|ZZF01 XX|NAV", "universeId": "fixture_fonds",
            "dateRule": regle or {"kind": "report"}, "observation": {"requested": requise, "observed": min(requise, "2026-11-27")}, **extra}


def projet(*liaisons, **champs):
    return {"reportingDate": None, "slides": [{"slideId": "s1", "elements": [{"elementId": "e1", "kind": "table", "bindings": list(liaisons)}]}], **champs}


def test_ancienne_date_manuelle_n_est_jamais_une_preuve_d_actualisation():
    assert pit.derniere_actualisation(projet(reportingDate="2026-09-30")) is None                       # sans marqueur : ancien PIT manuel
    assert pit.derniere_actualisation(projet(reportingDate="2026-09-30", pitContract="autre")) is None
    assert pit.derniere_actualisation(projet(reportingDate=None, pitContract=pit.PIT_CONTRAT)) is None
    assert pit.derniere_actualisation(projet(reportingDate="2026-13-45", pitContract=pit.PIT_CONTRAT)) is None
    assert pit.derniere_actualisation(projet(reportingDate="2026-11-30", pitContract=pit.PIT_CONTRAT)) == "2026-11-30"


def test_a_actualiser_seules_les_relatives_perimees_et_dates_fixes_independantes():
    sans_obs, sans_source = lien("sans-obs"), {**lien("sans-source"), "seriesId": None}
    sans_obs["observation"] = None
    p = projet(lien("rel-perimee", requise="2026-11-30"), lien("rel-fraiche", requise="2026-12-01"),
               lien("ytd-perimee", {"kind": "ytd"}, requise="2024-12-31"), lien("ytd-ok", {"kind": "ytd"}, requise="2025-12-31"),   # YTD de décembre 2026 = 31/12/2025
               lien("mois-perime", {"kind": "offset", "n": 1, "unit": "months"}, requise="2026-10-31"),
               lien("mois-ok", {"kind": "offset", "n": 1, "unit": "months"}, requise="2026-11-01"),
               lien("fixe", {"kind": "fixed", "date": "2026-09-30"}, requise="2026-09-30"),
               lien("dernier", {"kind": "latest"}, requise="2020-01-01"),                       # V154 : `latest` demande l'ancre (comme le moteur JS) : périmée si ancienne
               sans_obs, sans_source)
    retard = {x["bindingId"]: (x["enregistree"], x["voulue"]) for x in pit.a_actualiser(p, "2026-12-01")}
    assert retard == {"rel-perimee": ("2026-11-30", "2026-12-01"), "ytd-perimee": ("2024-12-31", "2025-12-31"), "mois-perime": ("2026-10-31", "2026-11-01"), "dernier": ("2020-01-01", "2026-12-01")}
    assert "fixe" not in {x["bindingId"] for x in pit.a_actualiser(p, "2027-06-30")}          # une date fixe ne vieillit jamais, quel que soit le PIT
    assert {x["bindingId"] for x in pit.a_actualiser(p, "2026-12-02")} >= {"rel-fraiche", "mois-ok"}   # le lendemain : les relatives à jour deviennent périmées

def test_avertissement_informatif_sans_effet_sur_le_modele():
    p = projet(lien(), reportingDate="2026-09-30")
    avant = copy.deepcopy(p)
    a = pit.avertissement(p, "2026-12-01")
    assert a["niveau"] == "info" and a["code"] == "donnees-a-actualiser" and "01/12/2026" in a["message"]
    assert "aucune enregistrée" in a["message"] and "n'actualise rien" in a["message"]                 # l'ancienne date manuelle n'est pas citée
    assert p == avant                                                                                  # aucune mutation
    p2 = projet(lien(), reportingDate="2026-11-30", pitContract=pit.PIT_CONTRAT)
    assert "30/11/2026" in pit.avertissement(p2, "2026-12-01")["message"]
    assert pit.avertissement(projet(lien(requise="2026-12-01")), "2026-12-01") is None                  # à jour : rien à signaler
    assert pit.avertissement(projet(lien("f", {"kind": "fixed", "date": "2026-09-30"}, requise="2026-09-30")), "2027-03-01") is None
