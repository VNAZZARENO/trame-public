"""P10-11 — export PowerPoint natif des axes de dates : timeScale « time » → VRAI axe temporel c:dateAx (graphique natif et
éditable, classeur embarqué avec de vraies dates), format des libellés, unités, limites ; clé absente → c:catAx historique.
Données synthétiques ; moteur d'export réel (TestClient)."""
import datetime as dt
import io
import os
import tempfile
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from lxml import etree
from pptx import Presentation

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_p10_11_echelle_temporelle import fabriquer, JAN

NS = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}


def exporter(projet, nom="Axe X"):
    from config import Settings
    from trame import projets
    from trame_api import creer_app
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=False, export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        cree = projets.creer(r, projet, nom)
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.pptx",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text
        return rep.content


def graphique(octets, nom):
    prs = Presentation(io.BytesIO(octets))
    for sh in prs.slides[0].shapes:
        if sh.has_chart and nom in sh.name:
            return sh.chart
    raise AssertionError("graphique introuvable : " + ", ".join(s.name for s in prs.slides[0].shapes))


def serie_excel(s):
    return (dt.date.fromisoformat(s) - dt.date(1899, 12, 30)).days


def test_axe_temporel_natif_dateax(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    fabriquer(page, pid, "el-courbe", {"s1": JAN}, {"timeScale": "time", "labelFormat": "day", "min": "2026-01-01", "max": "2026-01-31",
                                                    "ticks": {"mode": "classic", "majorStep": 10, "majorUnit": "days"}})
    projet = serveur(page, pid)
    nom = next(e for e in projet["slides"][0]["elements"] if e["elementId"] == "el-courbe")["name"]
    octets = exporter(projet)
    ch = graphique(octets, nom)
    xml = ch._chartSpace
    date_ax = xml.xpath(".//c:dateAx")
    assert len(date_ax) >= 1 and not xml.xpath(".//c:catAx")                       # vrai axe temporel, aucun axe de catégories
    ax = date_ax[0]
    g = lambda p: ax.xpath(p)  # noqa: E731
    assert g("c:numFmt/@formatCode") == ["dd/mm/yyyy"] and g("c:baseTimeUnit/@val") == ["days"]
    assert g("c:majorUnit/@val") == ["10"] and g("c:majorTimeUnit/@val") == ["days"]
    assert g("c:scaling/c:min/@val") == [str(serie_excel("2026-01-01"))] and g("c:scaling/c:max/@val") == [str(serie_excel("2026-01-31"))]
    # catégories = vraies dates (numRef) ; valeurs intactes et alignées sur leurs dates
    pts = xml.xpath(".//c:ser[1]/c:cat/c:numRef/c:numCache/c:pt/c:v/text()")
    assert [int(float(v)) for v in pts] == [serie_excel(x) for x, _ in JAN]
    vals = xml.xpath(".//c:ser[1]/c:val/c:numRef/c:numCache/c:pt/c:v/text()")
    assert [float(v) for v in vals] == [float(y) for _, y in JAN]
    # graphique natif, classeur Excel embarqué, dates originales
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(ch.part.chart_workbook.xlsx_part.blob))
    ligne = [(c[0].value, c[1].value) for c in wb.active.iter_rows(min_row=2, max_row=4)]
    assert [(v.date() if hasattr(v, "date") else v) for v, _ in ligne] == [dt.date.fromisoformat(x) for x, _ in JAN] and [y for _, y in ligne] == [y for _, y in JAN]
    xmls = b"".join(zipfile.ZipFile(io.BytesIO(octets)).read(n) for n in zipfile.ZipFile(io.BytesIO(octets)).namelist() if n.endswith(".xml"))
    assert b"timeScale" not in xmls and b"labelFormat" not in xmls and b"originalOrder" not in xmls
    if os.environ.get("TRAME_P10_PREUVES"):
        Path(os.environ["TRAME_P10_PREUVES"], "P10-11_axe_temporel_natif.pptx").write_bytes(octets)


def test_nuage_axe_x_decimales_et_limites_exactes(ws):  # noqa: F811
    import re
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage']")
    p = serveur(page, pid)
    e = next(x for x in p["slides"][0]["elements"] if x["elementId"] == "el-nuage")
    e["style"]["axisX"] = {**e["style"]["axisX"], "min": 7, "max": 13, "format": {"kind": "number", "decimals": 2, "currency": None}}
    r = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid, data={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})
    assert r.ok, r.text()
    xml = graphique(exporter(serveur(page, pid)), e["name"])._chartSpace
    ax = xml.xpath(".//c:valAx")[0]
    assert re.search(r"0[,.]00", ax.xpath("c:numFmt/@formatCode")[0]), ax.xpath("c:numFmt/@formatCode")
    assert [float(v) for v in ax.xpath("c:scaling/c:min/@val")] == [7.0] and [float(v) for v in ax.xpath("c:scaling/c:max/@val")] == [13.0]
    xs = [float(v) for v in xml.xpath(".//c:ser[1]/c:xVal//c:v/text()")]
    assert xs == [pt["x"] for pt in e["content"]["series"][0]["cachedPoints"]]          # observations intactes


def test_ancien_graphique_catax_inchange(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    fabriquer(page, pid, "el-courbe", {"s1": JAN}, {})                                           # clé absente : historique
    projet = serveur(page, pid)
    nom = next(e for e in projet["slides"][0]["elements"] if e["elementId"] == "el-courbe")["name"]
    xml = graphique(exporter(projet), nom)._chartSpace
    assert xml.xpath(".//c:catAx") and not xml.xpath(".//c:dateAx")
    assert xml.xpath(".//c:ser[1]/c:cat/c:strRef")
