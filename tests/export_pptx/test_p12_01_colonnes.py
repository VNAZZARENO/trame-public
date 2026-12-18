"""P12-01 — largeur des colonnes sur un axe de dates (chart-render.js réel, une session Chromium).

Le verrou navigateur commun est pris pour cette session seulement. Données synthétiques.
"""
import os
import sys
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from p12_01_mesure import MESURE, SCRIPTS, RACINE, element, verrou  # noqa: E402


def fins(n, y=2025, m=5):
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}-{monthrange(y, m)[1]:02d}")
        m += 1
        if m == 13:
            m, y = 1, y + 1
    return out


def largeurs(m, cle="s1"):
    cols = [c for c in m["cols"] if c["k"] == cle]
    xs = sorted(c["x"] + c["w"] / 2 for c in cols)
    pitch = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    return cols, pitch


@pytest.fixture(scope="module")
def page():
    from playwright.sync_api import sync_playwright
    with verrou():
        with sync_playwright() as pw:
            nav = pw.chromium.launch()
            pg = nav.new_page(viewport={"width": 1100, "height": 740})
            pg.set_content("<!doctype html><meta charset=utf-8><body style='margin:0;background:#fff'></body>")
            for s in SCRIPTS:
                pg.add_script_tag(path=str(RACINE / "static" / "js" / "atelier" / s))
            yield pg
            nav.close()


def rend(page, elt):
    return page.evaluate(MESURE, elt)


STY = {"seriesStyles": {"s1": {"chartType": "column", "color": "#2A78D6"},
                        "s2": {"chartType": "line", "color": "#1BAF7A", "showMarkers": False}}}


def test_mensuel_combine_reste_large(page):
    d = fins(13)
    m = rend(page, element("column", [("s1", [(x, 410) for x in d]), ("s2", [(x, 310) for x in d])], STY))
    cols, pitch = largeurs(m)
    assert len(cols) == 13 and min(c["w"] for c in cols) / min(pitch) >= 0.65
    assert abs(m["lines"][0]["first"][1] - 97) < 30   # la courbe est dessinée


def test_courbe_seule_sans_marge_p11_38(page):
    d = fins(13)
    m = rend(page, element("line", [("s2", [(x, 310) for x in d])]))
    ligne = m["lines"][0]
    assert abs(ligne["first"][0] - m["plot"]["L"]) < 0.6
    assert abs(ligne["last"][0] - m["plot"]["R"]) < 0.6
    assert not m["cols"]


def test_courbe_decalee_dun_jour_ne_mince_pas_les_colonnes(page):
    d = fins(13)
    ligne = [(x, 310) for x in d]
    ligne.append(("2025-06-01", 300))
    m = rend(page, element("column", [("s1", [(x, 410) for x in d]), ("s2", ligne)], STY))
    cols, pitch = largeurs(m)
    assert min(c["w"] for c in cols) / min(pitch) >= 0.55


def test_paire_serree_ne_mince_que_ses_colonnes_et_ne_chevauche_pas(page):
    d = fins(8)
    pts = [(d[0], 400)] + [("2025-06-05", 380)] + [(x, 400) for x in d[1:]]
    m = rend(page, element("column", [("s1", pts)]))
    cols = sorted(m["cols"], key=lambda c: c["x"])
    assert len(cols) == 9
    larges = sorted(c["w"] for c in cols)[-5:]
    etroites = sorted(c["w"] for c in cols)[:2]
    assert min(larges) > max(etroites) * 2
    for a, b in zip(cols, cols[1:]):
        assert a["x"] + a["w"] <= b["x"] + 0.6


def test_hebdo_groupe_axe_secondaire_negatifs(page):
    heb = [(date(2025, 5, 5) + timedelta(weeks=i)).isoformat() for i in range(8)]
    st = {"seriesStyles": {
        "s1": {"chartType": "column", "color": "#2A78D6"},
        "s2": {"chartType": "column", "color": "#EDA100", "axis": "secondary"},
        "s3": {"chartType": "line", "color": "#1BAF7A", "axis": "secondary"}}}
    vals = [410, -20, 0, 400, 15, -5, 380, 12]
    m = rend(page, element("column", [
        ("s1", list(zip(heb, vals))),
        ("s2", [(x, v / 10) for x, v in zip(heb, vals)]),
        ("s3", [(x, 1.5) for x in heb])], st))
    assert len([c for c in m["cols"] if c["k"] == "s1"]) == 8
    assert len([c for c in m["cols"] if c["k"] == "s2"]) == 8
    cols = sorted(m["cols"], key=lambda c: (round(c["x"], 2), c["k"]))
    for a, b in zip(cols, cols[1:]):
        assert a["x"] + a["w"] <= b["x"] + 0.6


def test_observation_unique_et_valeur_nulle(page):
    m = rend(page, element("column", [("s1", [("2025-05-31", 0), ("2025-05-31", None)]), ("s2", [("2025-06-01", 12)])], STY))
    cols, _ = largeurs(m)
    assert len(cols) == 1 and cols[0]["w"] > 40


def test_petit_graphique(page):
    d = fins(6)
    m = rend(page, element("column", [("s1", [(x, 10) for x in d]), ("s2", [(x, 3) for x in d])], STY, w=0.2, h=0.15))
    cols, pitch = largeurs(m)
    assert cols and min(c["w"] for c in cols) / min(pitch) >= 0.55
