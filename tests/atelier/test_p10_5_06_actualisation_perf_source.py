"""P10.5-06 — parcours HUMAIN : une source de formule associée par l'interface (PERF_SOURCE / PERF_YTD) reste
fonctionnelle après « Actualiser les données + recalculer » (performance réécrite en level-return-2 de même horizon).
Réutilise le banc Phase 6 des sources de formule (DataLoader factice, ancre Paris fixée au 31/08/2026)."""
import pytest
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_fx import cell
from test_p6_batch05_source import formula, setup_source, trame  # noqa: F401

LEGACY_START = {"1M": {"kind": "offset", "n": 1, "unit": "months"}, "3M": {"kind": "offset", "n": 3, "unit": "months"},
                "6M": {"kind": "offset", "n": 6, "unit": "months"}, "1A": {"kind": "offset", "n": 1, "unit": "years"}, "YTD": {"kind": "ytd"}}


@pytest.mark.parametrize("period", ["3M", "YTD"])
def test_actualisation_humaine_conserve_perf_source_simple_et_composee(app, period):  # noqa: F811
    page, pid = setup_source(app, period)                                   # association par la sidebar Données
    formula(page, 1, 2, "=A1*2")                                            # formule composée dépendante
    avant = save(page, pid)
    t0 = avant["slides"][0]["elements"][0]
    assert t0["content"]["rows"][0]["cells"]["c1"]["formula"]["state"] == "valid"
    page.locator("[data-ref=btnRecalculate]").click()
    page.get_by_role("menuitem", name="Actualiser les données + recalculer", exact=True).click()
    expect(page.locator("[data-ref=calculationStatus]")).to_have_attribute("data-state", "fresh", timeout=30000)
    expect(cell(page, 1, 1)).not_to_have_text("#SOURCE!")
    apres = save(page, pid)                                                 # persistance et relecture (API historique de l'interface)
    t = apres["slides"][0]["elements"][0]
    c = t["content"]["rows"][0]["cells"]
    perf = next(b for b in t["bindings"] if b["bindingId"] == c["c1"]["formula"]["sourceBindingId"])["performance"]
    assert perf["version"] == "level-return-2" and perf["startRule"] == LEGACY_START[period], perf     # même horizon
    assert c["c1"]["formula"]["state"] == "valid" and c["c1"]["value"] == pytest.approx(perf["end"]["value"] / perf["start"]["value"] - 1, rel=1e-12)
    assert c["c2"]["formula"]["state"] == "valid" and c["c2"]["value"] == pytest.approx(2 * c["c1"]["value"])
    assert c["c1"]["formula"]["expr"] == t0["content"]["rows"][0]["cells"]["c1"]["formula"]["expr"]          # expression conservée
