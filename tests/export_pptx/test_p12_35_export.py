"""Le classeur embarqué conserve une série native, sa convention et ses points."""
import io
import os
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pptx import Presentation
from test_p10_11_d3_d5_export import graphe
from trame import projets
from trame_api import creer_app


def fixture(tmp_path):
    points = [("2023-02-28", 0), ("2024-02-28", .04), ("2025-02-28", .0816), ("2026-02-28", .124864)]
    r, m, ch = graphe(tmp_path, [points], {"timeScale":"index"}, "line", nom="Objectif P12-35")
    r.export_pdf = True
    m["calculationContract"] = "trame-calc-1"
    s = ch["content"]["series"][0]
    s["label"] = "Objectif (synthétique)"
    s["synthetic"] = dict(type="annual-target", id="objectif", name="Objectif", rate=4,
        method="compound", rule=dict(kind="fixed", date=points[0][0], reference=points[-1][0]),
        frequency="yearly", anchor="2026-02-28")
    ch["style"]["axisY"]["format"] = dict(kind="percent", percentBasis="fraction", decimals=2, currency=None)
    ch["style"]["showLegend"] = True
    ch["style"]["axisY"].update(min=0, max=.16, ticks={"majorStep":.04})
    return r, m, points


def test_native_and_catalogue(tmp_path):
    r, m, pts = fixture(tmp_path)
    api = TestClient(creer_app(r))
    url = "/api/series-synthetiques"
    payload = dict(name="Objectif", rate=4, type="annual-target", method="compound")
    catalog = api.put(url,json={"base":0,"model":payload}).json()
    assert catalog["revision"] == 1
    model = catalog["models"][0]
    api2 = TestClient(creer_app(r))
    assert api2.get(url).json() == catalog
    assert api2.put(url,json={"base":0,"model":dict(model,rate=5)}).status_code == 409
    assert api2.put(url,json={"base":1,"model":dict(model,rate=-100)}).status_code == 422
    p = projets.creer(r,m,"P12-35")
    assert api2.put(url,json={"base":1,"model":dict(model,rate=5)}).json()["models"][0]["rate"] == 5
    assert api.get("/api/projets/"+p["projectId"]).json()["slides"][0]["elements"][0]["content"]["series"][0]["synthetic"]["rate"] == 4
    copied = api.post(f"/api/projets/{p['projectId']}/dupliquer", json={"auteur":"P12-35"}).json()
    replica = api.get("/api/projets/" + copied["projectId"]).json()
    before = p["slides"][0]["elements"][0]["content"]["series"][0]
    after = replica["slides"][0]["elements"][0]["content"]["series"][0]
    assert before["bindingId"] != after["bindingId"]
    assert before["synthetic"] == after["synthetic"]
    assert before["cachedPoints"] == after["cachedPoints"]
    response = api.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision":p["trame"]["revision"],"confirmations":["origine-indisponible"]})
    assert response.status_code == 200,response.text
    chart = next(sh.chart for sh in Presentation(io.BytesIO(response.content)).slides[0].shapes if sh.has_chart)
    assert list(chart.series[0].values) == [v for _,v in pts]
    assert chart.series[0].name == "Objectif (synthétique)"
    book = load_workbook(io.BytesIO(chart.part.chart_workbook.xlsx_part.blob)).active
    assert [book[f"B{i}"].value for i in range(2, 6)] == [v for _,v in pts]
    assert chart._chartSpace.xpath(".//c:valAx/c:numFmt/@formatCode")[0].endswith('"%')
    dest = Path(os.environ.get("TRAME_P35_PROUVES",tmp_path))
    (dest/"Objectif-P12-35.pptx").write_bytes(response.content)


def test_pdf(tmp_path):
    r,m,_ = fixture(tmp_path)
    p = projets.creer(r,m,"P12-35 PDF")
    response = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pdf", json={"revision":p["trame"]["revision"]})
    assert response.status_code == 200,response.text
    dest = Path(os.environ.get("TRAME_P35_PROUVES",tmp_path))
    pdf = dest/"Objectif-P12-35.pdf"
    pdf.write_bytes(response.content)
    import subprocess
    local = Path(os.environ["LOCALAPPDATA"])/"Microsoft/WinGet/Packages"
    tool = next(local.glob("oschwartz10612.Poppler*/poppler-*/Library/bin/pdftotext.exe"), "pdftotext")
    text = subprocess.check_output([str(tool),"-enc","UTF-8",str(pdf),"-"]).decode()
    print(text)
    assert "Objectif (synthétique)" in text and "12,00" in text

