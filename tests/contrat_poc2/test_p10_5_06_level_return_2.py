"""P10.5-06 — compatibilité level-return-1 / level-return-2 des sources de formule (formula-source.js).
Une actualisation distante réécrit la performance en level-return-2 (date-selection.js, P10-26) : PERF_SOURCE et PERF_YTD,
simples et composées, doivent la lire QUAND sa règle de début est EXACTEMENT l'horizon demandé (period-performance.js
LEGACY_START) ; tout autre horizon, ou une règle non canonique, reste refusé (#SOURCE!). level-return-1 inchangé.
Moteur de calcul existant seulement ; données synthétiques."""
import copy
from decimal import Decimal

import pytest

from test_p6_batch05_source import PERIOD_START, sample, source_engine  # noqa: F401  (fixture du moteur de calcul réel)
from trame.calculations import errors

REGLES = {"1M": {"kind": "offset", "n": 1, "unit": "months"}, "3M": {"kind": "offset", "n": 3, "unit": "months"},
          "6M": {"kind": "offset", "n": 6, "unit": "months"}, "1A": {"kind": "offset", "n": 1, "unit": "years"}, "YTD": {"kind": "ytd"}}
CALCUL = '''p=>{const e=p.slides[0].elements[0];DeckMaker.calculationModel.recalculate(e,p.reportingDate);return p;}'''


def v2(period, expr=None, start_rule=None, start=100, end=110):
    """Même échantillon que le contrat level-return-1, performance réécrite en level-return-2 (forme de date-selection.js)."""
    p = sample(period, start=start, end=end)
    e = p["slides"][0]["elements"][0]
    b = e["bindings"][0]
    perf = b["performance"]
    b["performance"] = {"version": "level-return-2", "startRule": copy.deepcopy(start_rule if start_rule is not None else REGLES[period]),
                        "source": perf["source"], "maxAgeDays": perf["maxAgeDays"], "anchor": p["reportingDate"],
                        "start": perf["start"], "end": perf["end"]}
    if expr:
        e["content"]["rows"][0]["cells"]["c1"]["formula"]["expr"] = expr
    return p


def cellules(r):
    return r["slides"][0]["elements"][0]["content"]["rows"][0]["cells"]


@pytest.mark.parametrize("period", list(PERIOD_START))
@pytest.mark.parametrize("composee", [False, True])
def test_level_return_2_meme_horizon_lu_simple_et_compose(source_engine, period, composee):
    appel = 'PERF_YTD()' if period == "YTD" else f'PERF_SOURCE("{period}")'
    expr = f"={appel}*2" if composee else f"={appel}"
    p = v2(period, expr, end=110)
    assert not errors(p)                                                      # contrat serveur : level-return-2 valide
    c = cellules(source_engine.evaluate(CALCUL, p))
    attendu = (Decimal(110) / Decimal(100) - 1) * (2 if composee else 1)
    assert c["c1"]["formula"]["state"] == "valid", c
    assert abs(Decimal(str(c["c1"]["value"])) - attendu) < Decimal("1e-13")
    assert c["c2"]["value"] == pytest.approx(c["c1"]["value"] * 2)               # dépendance recalculée


@pytest.mark.parametrize("period,autre", [("1M", "3M"), ("3M", "1M"), ("6M", "1A"), ("1A", "6M"), ("YTD", "1M"), ("1M", "YTD")])
def test_level_return_2_horizon_different_refuse(source_engine, period, autre):
    p = v2(period, start_rule=REGLES[autre])                                    # formule « period », performance « autre »
    c = cellules(source_engine.evaluate(CALCUL, p))
    assert c["c1"]["formula"]["state"] == "error" and c["c1"]["formula"]["error"] == "#SOURCE!" and c["c1"]["value"] is None, c


@pytest.mark.parametrize("regle", [{"kind": "offset", "n": 1, "unit": "months", "extra": 1}, {"kind": "offset", "n": 30, "unit": "days"},
                                   {"kind": "offset", "n": "1", "unit": "months"}, {"kind": "fixed", "date": "2026-07-31"}, None])
def test_level_return_2_regle_non_canonique_refusee(source_engine, regle):
    p = v2("1M", start_rule=regle if regle is not None else {})
    if regle is None:
        p["slides"][0]["elements"][0]["bindings"][0]["performance"].pop("startRule")
    c = cellules(source_engine.evaluate(CALCUL, p))
    assert c["c1"]["formula"]["state"] == "error" and c["c1"]["value"] is None, c


@pytest.mark.parametrize("period", list(PERIOD_START))
def test_level_return_1_inchange(source_engine, period):
    c = cellules(source_engine.evaluate(CALCUL, sample(period, end=95)))
    assert c["c1"]["formula"]["state"] == "valid" and abs(Decimal(str(c["c1"]["value"])) - (Decimal(95) / Decimal(100) - 1)) < Decimal("1e-13")
