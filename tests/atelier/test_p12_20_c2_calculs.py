"""P12-20 (complément C2) — série PARTAGÉE sur 3 cellules : formule utilisant les cellules liées, actualisation distante simulée, tri automatique.
Banc : fixtures V219 (catalogue/points simulés dans le navigateur) avec le moteur de calcul activé côté serveur ; données synthétiques."""
import os
import re

import pytest
from playwright.sync_api import expect

import test_p11_27_v219_interface as V
from test_p11_27_v219_interface import (  # noqa: F401
    session219, search, expand, check, live_element, open_table, next_dates, value, START)
from test_panneau_donnees import _lancer_trame
from test_p12_20_serie_multi_cellules import _saisir, _liaisons


@pytest.fixture(scope="module")
def local(tmp_path_factory):
    anciens = {n: os.environ.get(n) for n in ("TRAME_PHASE6_CALCULATIONS", "TRAME_PHASE6_FORMULA_SOURCES")}
    for n in anciens:
        os.environ[n] = "1"
    try:
        server, url = _lancer_trame(tmp_path_factory.mktemp("p12_20_calc"), "http://127.0.0.1:9/api")
    finally:
        for n, v in anciens.items():
            if v is None:
                os.environ.pop(n, None)
            else:
                os.environ[n] = v
    yield url
    server.should_exit = True


def _cell(page, eid, r, c):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] tbody tr:nth-child({r}) td:nth-child({c})")


def _valeurs(el):
    return [row["cells"]["c1"] for row in el["content"]["rows"]]


def test_serie_partagee_formule_actualisation_et_tri_automatique(session219):
    page, st, url = session219
    _, eid = open_table(page, st, url, rows=4, cols=1, targets=3)     # r1..r3 liées à la même série, r4 = formule
    search(page, "MXEF"); expand(page)
    sid = st["data"]["series"][0]["seriesId"]
    check(page, sid)
    next_dates(page)
    scope = page.locator("[data-ds=scope]")
    jours = {"r1|c1": "2026-10-30", "r2|c1": "2026-10-01", "r3|c1": "2026-11-20"}
    for cle, jour in jours.items():
        scope.select_option(cle)
        _saisir(page, jour)                                           # niveau à une date propre à chaque cellule
    page.locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    page.keyboard.press("Escape")
    el = live_element(page, eid)
    v = lambda j: value(sid, __import__("datetime").date.fromisoformat(j))
    c = _valeurs(el)
    assert [x["value"] for x in c[:3]] == [pytest.approx(v(j)) for j in jours.values()]
    # formule utilisant deux cellules liées
    _cell(page, eid, 4, 1).click()
    page.keyboard.type("=A1+A3")
    page.keyboard.press("Enter")
    el = live_element(page, eid)
    f = _valeurs(el)[3]
    assert f["formula"]["state"] == "valid" and f["value"] == pytest.approx(v("2026-10-30") + v("2026-11-20")), f
    # actualisation (données de la série décalées de +1000 côté source simulée) : les trois liaisons restent sur la même série et gardent leur période
    def points(route):
        from urllib.parse import parse_qs, urlparse
        import datetime as dt
        n = next(i for i, s in enumerate(st["data"]["series"]) if s["seriesId"] == parse_qs(urlparse(route.request.url).query)["serie"][0])
        pts = [{"date": (START + dt.timedelta(days=i)).isoformat(), "value": (n + 1) * 100 + i / 100 + 1000} for i in range((V.END - START).days + 1)]
        route.fulfill(json={"points": pts})
    page.route("**/api/donnees/points*", points)
    page.locator("[data-ref=btnRecalculate]").click()
    page.get_by_role("menuitem", name="Actualiser les données + recalculer", exact=True).click()
    expect(page.locator("[data-ref=calculationStatus]")).to_have_attribute("data-state", "fresh", timeout=30000)
    el = live_element(page, eid)
    c = _valeurs(el)
    assert [x["value"] for x in c[:3]] == [pytest.approx(v(j) + 1000) for j in jours.values()]
    assert [b["seriesId"] for b in el["bindings"] if b.get("seriesId")] == [sid] * 3
    assert c[3]["value"] == pytest.approx(v("2026-10-30") + v("2026-11-20") + 2000)
    # tri automatique croissant sur la colonne : liaisons et formule suivent leurs lignes
    _cell(page, eid, 1, 1).click()
    page.locator(".dm-sortsplit__arrow").click()
    page.locator(".dm-workspace-menu").locator(".dm-workspace-menu__label", has_text=re.compile("^Tri croissant$")).click()
    el = live_element(page, eid)
    c = _valeurs(el)
    assert [b["seriesId"] for b in el["bindings"] if b.get("seriesId")] == [sid] * 3
    liees = [x for x in c if x.get("bindingId")]
    assert len(liees) == 3 and sorted(x["value"] for x in liees) == [pytest.approx(v(j) + 1000) for j in sorted(jours.values())]
    ligne_f = next(x for x in c if x.get("formula"))
    refs = [int(n) for n in re.findall(r"A(\d+)", ligne_f["formula"]["expr"])]
    assert ligne_f["formula"]["state"] == "valid" and ligne_f["value"] == pytest.approx(sum(c[n - 1]["value"] for n in refs)), ligne_f
