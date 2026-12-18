"""P10-11 — échelle temporelle proportionnelle (style.axisX.timeScale = « time ») dans le VRAI rendu du Workspace.
Oracle indépendant : les positions horizontales mesurées dans le SVG sont comparées à des différences de jours calculées ici
(datetime), jamais au moteur de rendu. Anciens graphiques (clé absente) : espacement historique inchangé."""
import datetime as dt
import json
import os
from pathlib import Path

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur

DOSSIER = os.environ.get("TRAME_P10_PREUVES")


def jour(s):
    return dt.date.fromisoformat(s).toordinal()


def fabriquer(page, pid, eid, series, axe=None, typ="line", marqueurs=True):
    """Réécrit un graphique du banc (données synthétiques) puis recharge : series = {clé: [(x, y), …]}."""
    p = serveur(page, pid)
    e = next(x for s in p["slides"] for x in s["elements"] if x["elementId"] == eid)
    cles = [s["seriesKey"] for s in e["content"]["series"]]
    e["content"]["chartType"] = typ
    for s in e["content"]["series"]:
        s["cachedPoints"] = [{"x": x, "y": y} for x, y in series.get(s["seriesKey"], [])]
        e["style"]["seriesStyles"][s["seriesKey"]]["showMarkers"] = marqueurs
        e["style"]["seriesStyles"][s["seriesKey"]].pop("chartType", None)       # toutes les séries du type principal, axe principal
        e["style"]["seriesStyles"][s["seriesKey"]].pop("axis", None)
    e["style"].pop("axisY2", None)
    for k in cles:
        if k not in series:
            e["content"]["series"] = [s for s in e["content"]["series"] if s["seriesKey"] != k]
            e["style"]["seriesStyles"].pop(k, None)
    e["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "date", "decimals": 0, "currency": None}, **(axe or {})}
    r = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid, data={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})
    assert r.ok, r.text()
    page.reload()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{eid}'] svg")


def points(page, eid):
    """cx des marqueurs (courbes), trié."""
    return sorted(page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg circle[stroke-width='1']`)].map(c => +c.getAttribute('cx'))", eid))


def barres(page, eid):
    return page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg rect[data-chart-part=series]`)].map(r => [+r.getAttribute('x'), +r.getAttribute('width'), r.getAttribute('data-chart-key')])", eid)


def cap(page, nom):
    if DOSSIER:
        d = Path(DOSSIER) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


JAN = [("2026-01-01", 1), ("2026-01-02", 2), ("2026-01-31", 3)]


def test_rapport_29_et_ancien_graphique_inchange(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    fabriquer(page, pid, "el-courbe", {"s1": JAN}, {"timeScale": "time"})
    cx = points(page, "el-courbe")
    assert len(cx) == 3
    assert abs((cx[2] - cx[1]) / (cx[1] - cx[0]) - 29) < 0.05, cx                 # 29 jours contre 1 jour
    xs = page.evaluate("() => [...document.querySelectorAll(\".dm-workspace-slide [data-dm-element-id='el-courbe'] [data-dm-ticks=x] text\")].map(t => [+t.getAttribute('x'), t.textContent.length])")
    assert len(xs) >= 2 and all(b[0] - a[0] >= 20 for a, b in zip(xs, xs[1:])), xs     # libellés sans chevauchement (positions réelles)
    cap(page, "P10-11_4_echelle_proportionnelle")
    fabriquer(page, pid, "el-courbe", {"s1": JAN}, {})                             # clé absente : bandes égales (historique)
    cx = points(page, "el-courbe")
    assert abs((cx[2] - cx[1]) - (cx[1] - cx[0])) < 0.05, cx
    cap(page, "P10-11_5_ancien_graphique_par_observation")


def test_dates_non_triees_identiques_limites_leap_et_observation_unique(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    # non triées : positions proportionnelles aux vrais jours, quel que soit l'ordre de saisie ; données non modifiées
    desordre = [("2026-03-15", 5), ("2026-01-01", 1), ("2026-02-10", 3), ("2026-01-02", 2)]
    fabriquer(page, pid, "el-courbe", {"s1": desordre}, {"timeScale": "time"})
    cx = points(page, "el-courbe")
    jours = sorted(jour(x) for x, _ in desordre)
    for c, j in zip(cx, jours):
        assert abs((c - cx[0]) / (cx[-1] - cx[0]) - (j - jours[0]) / (jours[-1] - jours[0])) < 1e-3, (cx, jours)
    p = serveur(page, pid)
    assert [q["x"] for q in next(e for e in p["slides"][0]["elements"] if e["elementId"] == "el-courbe")["content"]["series"][0]["cachedPoints"]] == [x for x, _ in desordre]
    # années bissextiles : 28 fév → 1 mars = 2 jours en 2024, 1 jour en 2023
    for annee, attendu in ((2024, 2.0), (2023, 1.0)):
        fabriquer(page, pid, "el-courbe", {"s1": [(f"{annee}-02-27", 1), (f"{annee}-02-28", 2), (f"{annee}-03-02", 3)]}, {"timeScale": "time"})
        c = points(page, "el-courbe")
        assert abs((c[2] - c[1]) / (c[1] - c[0]) - (dt.date(annee, 3, 2) - dt.date(annee, 2, 28)).days) < 0.05
    # limites temporelles manuelles : 2 observations visibles, 3 conservées dans le modèle
    fabriquer(page, pid, "el-courbe", {"s1": JAN}, {"timeScale": "time", "min": "2026-01-02", "max": "2026-01-31"})
    assert len(points(page, "el-courbe")) == 2
    p = serveur(page, pid)
    assert len(next(e for e in p["slides"][0]["elements"] if e["elementId"] == "el-courbe")["content"]["series"][0]["cachedPoints"]) == 3
    # une seule observation : au centre, sans erreur
    fabriquer(page, pid, "el-courbe", {"s1": [("2026-05-05", 7)]}, {"timeScale": "time"})
    assert len(points(page, "el-courbe")) == 1
    # dates identiques (deux points le même jour) : jamais supprimés ni déplacés
    fabriquer(page, pid, "el-courbe", {"s1": [("2026-01-01", 1), ("2026-01-01", 2), ("2026-01-31", 3)]}, {"timeScale": "time"})
    cx = points(page, "el-courbe")
    assert len(cx) == 3 and cx[0] == cx[1] and abs(cx[2] - cx[0]) > 10


def test_colonnes_largeur_identique_sans_chevauchement_multi_series(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-combi']")
    s1 = [("2026-01-01", 1), ("2026-01-02", 2), ("2026-01-31", 3)]
    s2 = [("2026-01-01", 2), ("2026-01-02", 1), ("2026-01-31", 4)]
    fabriquer(page, pid, "el-combi", {"s1": s1, "s2": s2}, {"timeScale": "time"}, typ="column", marqueurs=False)
    b = barres(page, "el-combi")
    assert len(b) == 6
    largeurs = {round(w, 3) for _, w, _ in b}
    assert len(largeurs) == 1, largeurs                                            # largeur identique : jamais une durée
    tri = sorted(b)
    assert all(tri[i][0] + tri[i][1] <= tri[i + 1][0] + 0.01 for i in range(5)), tri      # aucun chevauchement
    centres = {}
    for x, w, k in b:
        centres.setdefault(k, []).append(x + w / 2)
    c1 = sorted(centres["s1"])
    assert abs((c1[2] - c1[1]) / (c1[1] - c1[0]) - 29) < 0.2, c1                 # positions selon les vraies dates (groupes décalés par série)
    cap(page, "P10-11_6_colonnes_dates_irregulieres")
