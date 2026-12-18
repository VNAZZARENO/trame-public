"""P11-36 — MICRO-PATCH V160 (D1) : le mot « Yield » seul n'est pas une preuve d'incompatibilité (indices High Yield acceptés), les vraies séries de
taux / rendements actuariels / spreads restent refusées, et l'ambigu passe par la déclaration ou la confirmation de V158. 10 scénarios ciblés.
Lancés sur V158 : les scénarios d'acceptation High Yield échouent (faux positif) ; sur V160 ils passent."""
from __future__ import annotations

import pytest

from test_p11_36_moteur_financier import A, DONNEES, cfg, moteur, niveaux  # noqa: F401
from test_p11_36_v158_defauts import calc_info

HYTR, HYPX, AGG, IG, YTM, HYYLD, HYSPR, FXS, MYST = ("u|HYTR|PX_LAST", "u|HYPX|PX_LAST", "u|AGG|PX_LAST", "u|IG|PX_LAST", "u|YTM|PX_LAST",
                                                     "u|HYY|YLD_YTM_MID", "u|HYS|PX_LAST", "u|FXS|PX_LAST", "u|MYS|PX_LAST")
FICHES = {
    HYTR: "ICE BofA Euro High Yield Total Return Index",
    HYPX: "Global High Yield Price Index",
    AGG: "Global Aggregate Total Return Index",
    IG: "Investment Grade Total Return Index",
    YTM: "Euro Corporate Yield to Maturity",
    HYYLD: "Euro High Yield Index",                      # libellé d'indice, mais champ de rendement actuariel : le champ prime
    HYSPR: "Euro High Yield Credit Spread",
    FXS: "Taux de change EUR/USD",
    MYST: "Série mystère n°7",
}
DONN = {**DONNEES, **{k: niveaux(30 + i, 100) for i, k in enumerate(FICHES)}}


def fiches(*ids):
    return {i: {"label": FICHES[i] + " · PX_LAST", "description": None, "ticker": i.split("|")[1], "universeLabels": []} for i in ids}


def essai(page, serie, **kw):
    c = cfg("daily", comps=[(A, "50", "EUR"), (serie, "50", "EUR")], fx={})
    c["components"][1].update(kw)
    return calc_info(page, c, DONN, fiches(serie))


# 1 à 4 : indices High Yield / Aggregate / Investment Grade (prix ou rendement total) acceptés
@pytest.mark.parametrize("serie", [HYTR, HYPX, AGG, IG])
def test_indices_obligataires_acceptes(moteur, serie):
    res = essai(moteur[1], serie)
    assert res.get("ok"), (FICHES[serie], res.get("error"))                          # V158 : « High Yield » refusé (faux positif)


# 5 à 7 : vraies séries de taux, rendements actuariels, spreads refusées (le champ explicite prime sur le libellé)
@pytest.mark.parametrize("serie", [YTM, HYYLD, HYSPR])
def test_series_de_taux_rendement_actuariel_et_spread_refusees(moteur, serie):
    res = essai(moteur[1], serie)
    assert res.get("code") == "incompatible" and res["seriesId"] == serie, res.get("perf")


# 8 : taux de change toujours accepté
def test_taux_de_change_accepte(moteur):
    assert essai(moteur[1], FXS).get("ok")


# 9 : série ambiguë (aucune preuve ni dans un sens ni dans l'autre) : déclaration ou confirmation nécessaire, jamais vérifiée d'office
def test_serie_ambigue_declaration_ou_confirmation(moteur):
    page = moteur[1]
    refus = essai(page, MYST, nature="unknown")
    assert refus.get("code") == "config" and "confirm" in refus["error"].lower()
    ok = essai(page, MYST, nature="unknown", levelConfirmed=True)
    assert ok.get("ok") and ok["nature"] == "unverified" and any("non vérifiée automatiquement" in n for n in ok["notes"])


# 10 : cas d'usage initial 80 % Investment Grade / 20 % High Yield, comparé à un indice High Yield ; une comparaison en rendement actuariel reste refusée
def test_benchmark_80_ig_20_hy_et_comparaison(moteur):
    page = moteur[1]
    c = cfg("monthly", comps=[(IG, "80", "EUR"), (HYTR, "20", "EUR")], fx={}, compare={"seriesId": HYPX, "currency": "EUR", "nature": "price"})
    res = calc_info(page, c, DONN, fiches(IG, HYTR, HYPX))
    assert res.get("ok") and res["state"] == "ok" and res["compare"] is not None, res.get("error")
    c["compare"] = {"seriesId": YTM, "currency": "EUR", "nature": "price"}
    assert calc_info(page, c, DONN, fiches(IG, HYTR, YTM)).get("code") == "incompatible"
