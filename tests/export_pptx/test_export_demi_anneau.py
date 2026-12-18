"""P6-27 / P6-16 — demi-anneau exporté dans le moteur commun : anneau PowerPoint natif à secteur masqué EN PREMIER (90°),
pourcentages des seules parts visibles (plage c15 = formules du classeur), aucune étiquette ni entrée de légende pour le
secteur masqué, cadre aux position et largeur TRAME prolongé vers le bas (limite mesurée dans PowerPoint), géométrie du
demi-cercle du Workspace. Données synthétiques."""
from __future__ import annotations

import io

import openpyxl
from pptx import Presentation
from pptx.oxml.ns import qn

from conftest import fixture_projet

C15 = "{http://schemas.microsoft.com/office/drawing/2012/chart}"


def test_demi_anneau_natif_secteur_masque_et_pourcentages(client, enregistrer):
    p = enregistrer(fixture_projet())
    rap = client.post(f"/api/projets/{p['projectId']}/export/rapport", json={"revision": p["trame"]["revision"]}).json()
    assert rap["exportable"] is True
    assert {"demi-anneau", "demi-anneau-cadre"} <= {a["code"] for a in rap["avertissements"]}
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    s3 = list(Presentation(io.BytesIO(rep.content)).slides)[2]
    sh = [x for x in s3.shapes if x.has_chart][3]
    cs = sh.chart._chartSpace
    an = cs.find(".//" + qn("c:doughnutChart"))
    assert an.find(qn("c:firstSliceAng")).get("val") == "90" and an.find(qn("c:holeSize")).get("val") == "50"
    ser = an.find(qn("c:ser"))
    dpts = ser.findall(qn("c:dPt"))
    assert dpts[0].find(qn("c:idx")).get("val") == "0" and dpts[0].find(qn("c:spPr")).find(qn("a:noFill")) is not None
    assert [d.find(qn("c:spPr")).find(qn("a:solidFill")).find(qn("a:srgbClr")).get("val") for d in dpts[1:]] == ["2A78D6", "1BAF7A", "EDA100"]
    dls = ser.find(qn("c:dLbls"))
    premier = dls.findall(qn("c:dLbl"))[0]
    assert premier.find(qn("c:idx")).get("val") == "0" and premier.find(qn("c:delete")).get("val") == "1"
    assert cs.find(".//" + qn("c:legendEntry")).find(qn("c:delete")).get("val") == "1"
    plage = ser.find(".//" + C15 + "datalabelsRange")
    assert plage.find(C15 + "f").text == "Feuil1!$C$2:$C$5"
    assert [v.text for v in plage.iter(qn("c:v"))] == ["40 %", "35 %", "25 %"]
    ws = openpyxl.load_workbook(io.BytesIO(sh.chart.part.chart_workbook.xlsx_part.blob)).worksheets[0]
    assert ws.title == "Feuil1" and ws["B2"].value == "=SUM(B3:B5)" and [ws[f"B{i}"].value for i in (3, 4, 5)] == [40, 35, 25]
    assert ws["C3"].value.startswith("=IF(AND(ISNUMBER(B3)") and "/$B$2" in ws["C3"].value
    # cadre : position et largeur TRAME ; hauteur prolongée sous la zone visible (PowerPoint borne la zone de tracé au cadre)
    el = next(e for e in p["slides"][2]["elements"] if e["elementId"] == "el-demi")["layout"]
    assert (sh.left, sh.top, sh.width) == (round(el["x"] * 960 * 12700), round(el["y"] * 540 * 12700), round(el["width"] * 960 * 12700))
    assert sh.height > round(el["height"] * 540 * 12700)
    ml = cs.find(".//" + qn("c:plotArea")).find(qn("c:layout")).find(qn("c:manualLayout"))
    w, h = float(ml.find(qn("c:w")).get("val")) * sh.width, float(ml.find(qn("c:h")).get("val")) * sh.height
    assert abs(w - h) < 2 * 12700                                    # zone de tracé circulaire (cercle complet)
    bas_cercle = float(ml.find(qn("c:y")).get("val")) * sh.height + h
    assert abs(bas_cercle - sh.height) <= 2 * 12700                  # le cadre contient juste le cercle
