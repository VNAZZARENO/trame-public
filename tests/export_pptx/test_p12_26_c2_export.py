"""Pourcentages des deux axes, sans conversion des observations."""
import io
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pptx import Presentation
from test_p10_11_d3_d5_export import graphe, cache
from trame import projets
from trame_api import creer_app


def export(tmp_path, fraction, extension, aligned=False):
    aligned = aligned or extension == "pdf"
    def points(frac):
        values = [-.08, 0, .0642, .08, None] if frac else [-8, 0, 6.42, 8, None]
        if aligned:
            values[0] = -.02 if frac else -2
        return [(f"2026-01-0{i}", v) for i, v in enumerate(values, 1)]

    def axis(frac):
        fmt = dict(kind="percent", decimals=1, currency=None)
        if frac:
            fmt["percentBasis"] = "fraction"
        return dict(show=True, title=None, min=-.08 if frac else -8, max=.08 if frac else 8, format=fmt)

    data = [points(fraction), points(not fraction)]
    r, m, ch = graphe(tmp_path, data, {"timeScale":"index"}, "column")
    r.export_pdf = True
    r.dataloader_url = "http://127.0.0.1:9/api"
    m["calculationContract"] = "trame-calc-1"
    ch["style"].update(axisY=axis(fraction), axisY2=axis(not fraction))
    if aligned:
        for key in ("axisY", "axisY2"):
            ax = ch["style"][key]
            ax["min"] = -ax["max"] / 4
    ch["style"]["seriesStyles"]["s2"].update(chartType="line", axis="secondary")
    p = projets.creer(r, m, "C2")
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.{extension}",
        json={"revision":p["trame"]["revision"], "confirmations":["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    path = Path(os.environ.get("TRAME_P12_26A_DIR", tmp_path)) / ("fraction-" + ("Y" if fraction else "Y2") + "." + extension)
    if aligned and extension == "pptx":
        path = path.with_name("axes-" + path.name)
    path.write_bytes(rep.content)
    return path, data


@pytest.mark.parametrize("fraction", [True, False])
@pytest.mark.parametrize("aligned", [False, True])
def test_pptx(tmp_path, fraction, aligned):
    path, data = export(tmp_path, fraction, "pptx", aligned)
    chart = next(s.chart for s in Presentation(path).slides[0].shapes if s.has_chart)
    xml = chart._chartSpace
    codes = xml.xpath(".//c:valAx/c:numFmt/@formatCode")
    book = load_workbook(io.BytesIO(chart.part.chart_workbook.xlsx_part.blob)).active
    print(codes, xml.xpath(".//c:val/c:numRef/c:numCache/c:formatCode/text()"), book["B2"].number_format, book["C2"].number_format)
    assert len(codes) == 2
    for i, series in enumerate(data):
        expected = [v for _, v in series]
        assert [float(v) if v is not None else None for v in cache(xml,i,"val")] == expected
        assert [book.cell(k,i+2).value for k in range(2,7)] == expected
        suffix = ('"%' if fraction == (i==0) else '" %"')
        assert codes[i].endswith(suffix)
        assert book.cell(2,i+2).number_format == codes[i]
        assert xml.xpath(".//c:val/c:numRef/c:numCache/c:formatCode/text()")[i] == codes[i]


@pytest.mark.parametrize("fraction", [True, False])
def test_pdf(tmp_path, fraction):
    path, _ = export(tmp_path, fraction, "pdf")
    tool = shutil.which("pdftotext") or next((Path(os.environ["LOCALAPPDATA"])/"Microsoft/WinGet/Packages").glob("oschwartz10612.Poppler*/poppler-*/Library/bin/pdftotext.exe"), None)
    if not tool:
        pytest.skip("Poppler indisponible")
    text = subprocess.check_output([str(tool), "-enc", "UTF-8", str(path), "-"]).decode()
    print(text)
    labels = re.findall(r"-?\d+,\d+\s*%", text)
    for expected in ["8,0%", "-2,0%", "0,0%", "2,0%", "4,0%", "6,0%"]:
        assert [re.sub(r"\s","",v) for v in labels].count(expected) >= 2
