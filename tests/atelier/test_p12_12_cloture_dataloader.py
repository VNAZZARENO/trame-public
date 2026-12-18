"""C8 en Edge : catalogue TRAME, observations synthétiques et actualisation globale."""
import json
import os
import threading
from urllib.parse import parse_qs, urlparse

import pytest
from playwright.sync_api import expect

from conftest import ServeurLocal
from test_p5_batch3_clipboard import app
from test_p7_cache_recalculation_workspace import command, status
from test_panneau_donnees import _lancer_trame
from test_phase5_sidebar_donnees import _FauxDataLoader, ouvrir_sidebar_clic_droit, relier_et_choisir, valider
from test_p12_12_cloture import RUBAN, capture, enregistrer, graphiques, objet, onglet, points, projet

TICKERS = ["ZZF01 XX", "ZZF02 XX"]
DATES = ["2026-08-28", "2026-08-31"]
VALEURS = [[108.28, 208.28], [108.31, 208.31]]


class ObservationsModifiables(_FauxDataLoader):
    def do_GET(self):
        url = urlparse(self.path)
        ticker = parse_qs(url.query).get("tickers", [""])[0]
        if url.path != "/api/universes/fixture_fonds/series" or ticker not in TICKERS:
            return super().do_GET()
        mode = self.server.mode
        rang = TICKERS.index(ticker)
        if mode == "invalide":
            observations = [999.0, 1000.0] if rang == 0 else [None, None]
            dates = DATES
        elif mode == "initial":
            dates, observations = DATES[:1], [VALEURS[0][rang]]
        else:
            dates, observations = DATES, [v[rang] for v in VALEURS]
        self.server.lectures.append((mode, ticker))
        contenu = json.dumps({"dates": dates, "tickers": [ticker], ticker: observations}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(contenu)


@pytest.fixture(scope="module")
def banc(tmp_path_factory):
    with ServeurLocal(("127.0.0.1", 0), ObservationsModifiables) as faux:
        faux.mode = "initial"
        faux.lectures = []
        thread = threading.Thread(target=faux.serve_forever, daemon=True)
        thread.start()
        ancienne = os.environ.get("TRAME_PHASE6_CALCULATIONS")
        os.environ["TRAME_PHASE6_CALCULATIONS"] = "1"
        try:
            serveur, adresse = _lancer_trame(
                tmp_path_factory.mktemp("p1212-dataloader"), f"http://127.0.0.1:{faux.server_address[1]}/api"
            )
        finally:
            if ancienne is None:
                os.environ.pop("TRAME_PHASE6_CALCULATIONS", None)
            else:
                os.environ["TRAME_PHASE6_CALCULATIONS"] = ancienne
        try:
            yield adresse, faux
        finally:
            serveur.should_exit = True
            faux.shutdown()
            thread.join(timeout=3)


@pytest.fixture(scope="module")
def trame(banc):
    return banc[0]


def verifier(p, date, valeurs):
    t = next(e for e in p["slides"][0]["elements"] if e["elementId"] == "t0")
    for row, ticker, valeur in zip(t["content"]["rows"], TICKERS, valeurs):
        cellule = row["cells"]["c2"]
        liaison = next(b for b in t["bindings"] if b["bindingId"] == cellule["bindingId"])
        assert liaison["seriesId"] == f"fixture_fonds|{ticker}|NAV"
        assert liaison["observation"] == {"observed": date, "requested": date}
        assert liaison["dateRule"]["kind"] == "latest"
        assert cellule["value"] == valeur
    gs = graphiques(p)
    assert len({g["elementId"] for g in gs}) == 2
    for g in gs:
        assert g["tableLink"]["tableElementId"] == "t0"
        assert [s["label"] for s in g["content"]["series"]] == ["Niveau"]
        assert points(g, "s1") == list(zip(TICKERS, valeurs))


def test_c8_catalogue_actualisation_et_refus(app, banc):
    page, _ = app([{"rows": 2, "cols": 2, "values": [[ticker, None] for ticker in TICKERS]}])
    _, faux = banc
    page.set_default_timeout(12000)
    ouvrir_sidebar_clic_droit(page, "t0")
    for n, ticker in enumerate(TICKERS, 1):
        page.locator(f".dm-tdp-cell[data-cell='r{n}|c2']").click()
        relier_et_choisir(page, ticker, "latest")
        valider(page)
    capture(page, "C8-catalogue-cellules-liees")
    page.keyboard.press("Escape")
    for _ in range(2):
        objet(page, "t0").locator("td[data-dm-row='r1'][data-dm-col='c1']").click()
        onglet(page, "Insertion")
        page.locator(RUBAN).get_by_role("button", name="Depuis un tableau", exact=True).click()
        page.locator("#dm-tcd-axis").select_option("c1")
        page.locator(".dm-tcd-series input[data-name=c2]").fill("Niveau")
        page.locator(".dm-tcd-foot .dm-ui-btn--primary").click()
        page.wait_for_selector(".dm-tcd", state="detached")
    verifier(projet(page), DATES[0], VALEURS[0])

    faux.mode = "actualise"
    command(page, "Actualiser les données + recalculer")
    status(page, "fresh")
    verifier(projet(page), DATES[1], VALEURS[1])
    assert {ticker for mode, ticker in faux.lectures if mode == "actualise"} == set(TICKERS)
    print("C8 source et graphiques", DATES[0], VALEURS[0], "vers", DATES[1], VALEURS[1])
    capture(page, "C8-actualisation-globale")

    enregistrer(page)
    sauvegarde = projet(page)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide table")
    assert projet(page)["slides"] == sauvegarde["slides"]
    verifier(projet(page), DATES[1], VALEURS[1])

    faux.mode = "invalide"
    avant = projet(page)
    command(page, "Actualiser les données + recalculer")
    status(page, "failure")
    expect(page.locator("[data-ref=calculationStatus]")).to_contain_text("Dernières valeurs validées conservées")
    assert {ticker for mode, ticker in faux.lectures if mode == "invalide"} == set(TICKERS)
    assert projet(page) == avant
    verifier(projet(page), DATES[1], VALEURS[1])
    print("C8 refus global : la valeur 1000 et la série sans observation ne modifient aucune cible.")
    capture(page, "C8-actualisation-invalide")
