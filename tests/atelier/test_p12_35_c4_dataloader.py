"""P12-35 C4 — benchmark synthétique dans un graphique automatisé par le VRAI parcours DataLoader de TRAME.

Serveur TRAME isolé (dossier temporaire, port libre) et faux DataLoader HTTP local : univers fictif « FUND_D fictif », deux séries de
NIVEAUX aux historiques décalés (fonds dès 2023, indice dès 2024 avec un trou de deux semaines). Liaison par le Catalogue de la sidebar,
période variable 2A, benchmark 4 % linéaire, comparaison en base 100, actualisation individuelle (page Dates) puis globale,
sauvegarde, F5, Undo / Redo, infobulle, exports PDF et PowerPoint. Aucun accès au DataLoader réel ni au serveur 7023.
Oracles calculés ici, indépendamment du moteur (niveaux générés par formule, anniversaires calendaires)."""
import datetime as dt
import io
import json
import os
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import uvicorn
from openpyxl import load_workbook
from playwright.sync_api import expect
from pptx import Presentation

from conftest import ServeurLocal
from config import Settings
from trame import donnees
from trame.synthetic_benchmarks import _duree
from trame_api import creer_app
from test_p9_06_sidebar_graphiques import element, ouvrir_donnees, sidebar
from test_p9_07_catalogue_dates_graphiques import enregistrer, graphique, projet, relier
from test_p10_25_sidebar_dates_graphiques import attendre, valider

UNIV = "fixture_pgf"
FONDS, INDICE = f"{UNIV}|ZZPGF XX|PX_LAST", f"{UNIV}|ZZIDX XX|PX_LAST"
JOURS = [dt.date(2023, 1, 2) + dt.timedelta(days=i) for i in range((dt.date(2026, 9, 30) - dt.date(2023, 1, 2)).days + 1)]
JOURS = [j for j in JOURS if j.weekday() < 5]
TROU = (dt.date(2025, 2, 10), dt.date(2025, 2, 21))   # indice sans observation : jamais interpolé


def niveau(ticker, j):
    k = JOURS.index(j)
    return round(100 * 1.0003 ** k, 6) if ticker == "ZZPGF XX" else round(200 * 1.0002 ** k, 6)


def historique(ticker):
    if ticker == "ZZPGF XX":
        return JOURS
    return [j for j in JOURS if j >= dt.date(2024, 1, 2) and not TROU[0] <= j <= TROU[1]]


class _Faux(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        url = urlparse(self.path)
        m = url.path.removeprefix("/api").strip("/").split("/")
        membres = [{"ticker": t, "name": n, "description": "Série fictive", "status": "active", "first_valid": d, "last_valid": "2026-09-30"}
                   for t, n, d in (("ZZPGF XX", "Fonds FUND_D fictif", "2023-01-02"), ("ZZIDX XX", "Indice fictif", "2024-01-02"))]
        if m == ["universes"]:
            corps = [{"universe": UNIV, "label": "FUND_D fictif", "in_store": True, "data_age_bd": 1,
                      "last_run": {"status": "ok", "finished_at": "2026-09-30T20:00:00+00:00"}}]
        elif m[-1] == "members":
            corps = membres
        elif m[-1] == "quality":
            corps = [{"field": "PX_LAST", "first_date": "2023-01-02", "last_date": "2026-09-30", "frequency": "quotidienne",
                      "update_frequency": "quotidienne", "missing_active": []}]
        elif m[-1] == "series":
            t = parse_qs(url.query)["tickers"][0]
            jours = historique(t)
            corps = {"dates": [j.isoformat() for j in jours], "tickers": [t], t: [niveau(t, j) for j in jours]}
        else:
            self.send_response(404)
            self.end_headers()
            return
        b = json.dumps(corps).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b)


@pytest.fixture(scope="module")
def serveur(tmp_path_factory):
    faux = ServeurLocal(("127.0.0.1", 0), _Faux)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    donnees.vider_cache()
    r = Settings(data_dir=tmp_path_factory.mktemp("p35-c4"), dataloader_url=f"http://127.0.0.1:{faux.server_address[1]}/api")
    r.export_pdf = r.export_pptx = True
    srv = uvicorn.Server(uvicorn.Config(creer_app(r), host="127.0.0.1", port=0, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.05)
    port = srv.servers[0].sockets[0].getsockname()[1]
    assert port not in (7023, 7033)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    faux.shutdown()
    donnees.vider_cache()


CREER = """async () => {
  const U = DeckMaker.utils;
  const c = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'P12-35 C4 FUND_D (fictif)', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + c.projectId)).json();
  const e = U.createElement('chart');
  e.elementId = 'FUND_D'; e.name = 'FUND_D'; e.content.chartType = 'line'; e.content.xKind = 'date';
  e.content.series[0].cachedPoints = []; e.content.series[0].label = 'Fonds';
  e.style.axisX.format = Object.assign({}, e.style.axisX.format, {kind: 'date'});
  e.style.axisY.format = {kind: 'number', decimals: 1, currency: null};
  e.style.showLegend = true;
  e.layout = {x: 0.08, y: 0.1, width: 0.6, height: 0.7, rotation: 0};
  p.slides[0].elements = [e];
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return p.projectId;
}"""

AFFICHE = """id => fetch('api/projets/' + id).then(r => r.json()).then(p => {
  const e = p.slides[0].elements[0], RB = DeckMaker.workspace.charts.rebased(e.content, e.style);
  return {origin: RB.origin, series: RB.content.series.map(s => ({label: s.label, points: s.cachedPoints}))};
})"""


def preuve(page, nom, eid=None):
    dest = os.environ.get("TRAME_P35_PROUVES")
    if dest:
        (page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']") if eid else page).screenshot(path=str(Path(dest) / f"{nom}.png"))


def avancer(page, jour):
    page.evaluate("d => { window.TRAME_PARIS_TODAY = d; }", jour)


def periode_2a(page):
    page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button")
    sidebar(page).locator("[data-ds-preset='2y']").click()
    attendre(page)


def oracle(origine, jour):
    """Base 100 attendue au jour `jour` pour (fonds, indice, benchmark), depuis l'origine commune."""
    o, j = dt.date.fromisoformat(origine), dt.date.fromisoformat(jour)
    return (100 * niveau("ZZPGF XX", j) / niveau("ZZPGF XX", o), 100 * niveau("ZZIDX XX", j) / niveau("ZZIDX XX", o),
            100 * (1 + .04 * _duree(o, j)))


def premiere_commune(debut):
    d = dt.date.fromisoformat(debut)
    return next(j for j in historique("ZZIDX XX") if j >= d).isoformat()


def controler(page, pid, debut, fin):
    """Origine commune, base 100 des trois séries, valeurs exactes en fin de période, trou jamais comblé, sources intactes."""
    vue = page.evaluate(AFFICHE, pid)
    origine = premiere_commune(debut)
    assert vue["origin"] == origine, (vue["origin"], origine)
    f, i, b = (s["points"] for s in vue["series"])
    for s in (f, i, b):
        assert s[0]["x"] == origine and s[0]["y"] == 100
    attendu = oracle(origine, fin)
    for s, v in zip((f, i, b), attendu):
        assert s[-1]["x"] == fin and abs(s[-1]["y"] - v) < 1e-6, (s[-1], v)
    dans_trou = lambda s: [p for p in s if TROU[0].isoformat() <= p["x"] <= TROU[1].isoformat()]   # noqa: E731
    assert not dans_trou(i) and not dans_trou(b) and dans_trou(f)
    p = projet(page, pid)
    e = graphique(p, "FUND_D")
    brut = {b["bindingId"]: b for b in e["bindings"]}
    for s, t in zip(e["content"]["series"][:2], ("ZZPGF XX", "ZZIDX XX")):
        assert all(abs(q["y"] - niveau(t, dt.date.fromisoformat(q["x"]))) < 1e-9 for q in s["cachedPoints"])   # niveaux bruts conservés
        assert brut[s["bindingId"]]["dateRule"] == {"kind": "offset", "n": 2, "unit": "years"}
    return e


def test_c4_graphique_automatise_benchmark_actualisations_exports(navigateur, serveur):
    ctx = navigateur.new_context(viewport={"width": 1600, "height": 950})
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    ctx.add_init_script("window.TRAME_PARIS_TODAY = window.TRAME_PARIS_TODAY || '2026-08-31'")
    page, erreurs = ctx.new_page(), []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(serveur + "/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER)
    page.goto(f"{serveur}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='FUND_D']")

    # 1. deux séries reliées depuis le Catalogue (période variable 2A, fréquence source)
    ouvrir_donnees(page, "FUND_D")
    relier(page, 0, "ZZPGF", FONDS)
    periode_2a(page)
    valider(page)
    sidebar(page).locator("[data-act=add]").click()
    relier(page, 1, "ZZIDX", INDICE)
    periode_2a(page)
    valider(page)
    ids = {b["bindingId"]: b["seriesId"] for b in graphique(enregistrer(page, pid), "FUND_D")["bindings"]}
    assert sorted(ids.values()) == sorted([FONDS, INDICE])

    # 2. benchmark 4 % linéaire depuis l'univers « Séries synthétiques » ; comparaison en base 100 confirmée
    sidebar(page).locator(".dm-cdp-choice").nth(0).click()
    sidebar(page).locator("[data-act=link]").click()
    sidebar(page).locator("[data-universe=trame-synthetic]").click()          # visible malgré la recherche « ZZIDX » (correctif CSS V303)
    sidebar(page).locator("[data-input=catalog-search]").fill("")             # la recherche commune filtre aussi les modèles
    sidebar(page).locator("[data-act=syn-new]").click()
    sidebar(page).locator("[data-input=syn-name]").fill("Objectif FUND_D")
    sidebar(page).locator("[data-act=syn-save]").click()
    sidebar(page).locator(".dm-tdp-field", has_text="Objectif FUND_D").locator("[data-act=syn-pick]").click()
    page.wait_for_selector(".dm-cdp [data-syn-comparison]")
    assert sidebar(page).locator("[data-ds-preset='2y']").get_attribute("aria-pressed") == "true"   # période des séries reliées reprise
    expect(sidebar(page).locator("[data-act=apply]")).to_be_disabled()                              # aucun choix implicite
    sidebar(page).locator("[data-input=syn-mode]").select_option("base100")
    attendre(page)
    preuve(page, "05-c4-comparaison")
    expect(sidebar(page).locator("[data-act=apply]")).to_be_enabled()
    sidebar(page).locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")

    # C3 : identification dans la Sidebar
    choix = sidebar(page).locator(".dm-cdp-choice").nth(2)
    expect(choix).to_contain_text("Série synthétique · 4 % par an · Linéaire simple")
    expect(sidebar(page).locator("[data-count=linked]")).to_have_text("2 reliées")
    expect(sidebar(page).locator("[data-count=unlinked]")).to_have_text("0 non reliée")
    expect(sidebar(page).locator("[data-count=synthetic]")).to_have_text("1 synthétique")
    expect(sidebar(page).locator("[data-syn-origin]")).to_contain_text("02/09/2024")

    e = enregistrer(page, pid)
    e = controler(page, pid, "2024-08-31", "2026-08-31")
    s3 = e["content"]["series"][2]
    assert e["style"]["rebase"] is True and s3["synthetic"]["rule"] == {"kind": "offset", "n": 2, "unit": "years"}
    assert {b["bindingId"]: b["seriesId"] for b in e["bindings"] if b["seriesId"]} == ids                # liaisons inchangées
    expect(element(page, "FUND_D").locator("svg.dm-workspace-chart")).to_have_attribute("data-dm-origin", "2024-09-02")
    preuve(page, "06-c4-graphique")

    # infobulle : départ du benchmark à 100, identifié comme synthétique
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    xy = element(page, "FUND_D").locator("path[data-chart-part=series][data-chart-key=s3]").first.evaluate(
        "n => { const q = n.getPointAtLength(0), s = new DOMPoint(q.x, q.y).matrixTransform(n.getScreenCTM()); return [s.x, s.y]; }")
    page.mouse.move(*xy)
    bulle = page.locator(".dm-chart-observation")
    expect(bulle).to_contain_text("synthétique")
    expect(bulle).to_contain_text("Base 100")
    expect(bulle).to_contain_text("02/09/2024")
    preuve(page, "07-c4-infobulle")
    page.mouse.move(2, 2)

    # 3. Undo / Redo de l'ajout (base 100 comprise), sauvegarde et F5
    page.keyboard.press("Control+z")
    e = graphique(enregistrer(page, pid), "FUND_D")
    assert len(e["content"]["series"]) == 2 and "rebase" not in e["style"]
    page.keyboard.press("Control+y")
    e = graphique(enregistrer(page, pid), "FUND_D")
    assert len(e["content"]["series"]) == 3 and e["style"]["rebase"] is True
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='FUND_D'] svg[data-dm-origin='2024-09-02']")
    controler(page, pid, "2024-08-31", "2026-08-31")

    # 4. actualisation individuelle (page Dates du graphique) au 15/09/2026 : l'origine suit la période variable
    avancer(page, "2026-09-15")
    ouvrir_donnees(page, "FUND_D")
    sidebar(page).locator(".dm-cdp-choice").nth(0).click()
    sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-cdp[data-step=dates]")
    attendre(page)
    valider(page)
    enregistrer(page, pid)
    controler(page, pid, "2024-09-15", "2026-09-15")

    # 5. actualisation globale au 30/09/2026 : complète, sources relues, benchmark recalé
    avancer(page, "2026-09-30")
    page.locator("[data-ref=btnRecalculate]").click()
    page.get_by_text("Actualiser les données + recalculer", exact=True).click()
    expect(page.locator("[data-ref=calculationStatus]")).to_have_attribute("data-state", "fresh", timeout=30000)
    assert "partielle" not in (page.locator("[data-ref=calculationStatus]").get_attribute("title") or "")
    enregistrer(page, pid)
    e = controler(page, pid, "2024-09-30", "2026-09-30")
    assert e["content"]["series"][2]["synthetic"]["anchor"] == "2026-09-30"
    preuve(page, "08-c4-apres-actualisation", "FUND_D")

    # 6. exports natifs : base 100 au départ commun dans le classeur embarqué, PDF lisible
    rev = projet(page, pid)["trame"]["revision"]
    rep = page.request.post(f"{serveur}/api/projets/{pid}/export.pptx", data={"revision": rev, "confirmations": []})
    assert rep.ok, rep.text()
    graph = next(sh.chart for sh in Presentation(io.BytesIO(rep.body())).slides[0].shapes if sh.has_chart)
    lignes = list(load_workbook(io.BytesIO(graph.part.chart_workbook.xlsx_part.blob)).active.iter_rows(values_only=True))[1:]
    jours = [c.date().isoformat() if hasattr(c, "date") else c for c, *_ in lignes]
    assert lignes[0][1:] == (100, 100, 100) and jours == sorted(jours)
    for v, w in zip(lignes[-1][1:], oracle("2024-09-30", "2026-09-30")):
        assert abs(v - w) < 1e-6
    assert [s.name for s in graph.series][2] == "Objectif FUND_D (synthétique)"
    pdf = page.request.post(f"{serveur}/api/projets/{pid}/export.pdf", data={"revision": rev})
    assert pdf.ok, pdf.text()
    dest = Path(os.environ.get("TRAME_P35_PROUVES") or ".")
    if os.environ.get("TRAME_P35_PROUVES"):
        (dest / "P12-35-C4-FUND_D.pptx").write_bytes(rep.body())
        (dest / "P12-35-C4-FUND_D.pdf").write_bytes(pdf.body())
        local = Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WinGet/Packages"
        outil = next(local.glob("oschwartz10612.Poppler*/poppler-*/Library/bin/pdftotext.exe"), "pdftotext")
        texte = subprocess.check_output([str(outil), "-enc", "UTF-8", str(dest / "P12-35-C4-FUND_D.pdf"), "-"]).decode()
        assert "Objectif FUND_D (synthétique)" in texte and re.search(r"100,0", texte), texte
    ctx.close()
    assert not erreurs, erreurs
