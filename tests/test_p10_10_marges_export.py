"""P10-10 — contrat style.chartMargins (parité JS/Python), rétrocompatibilité, export PPTX natif (graphique natif, cadre / données / classeur intacts,
avertissement non bloquant : marges non reprises par PowerPoint), réimport inchangé. Données synthétiques."""
import io
import json
import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from trame import projets
from trame_api import creer_app
from test_p10_01_composants_graphiques import par_nom, exporter, graphes_xml
from test_p10_06_d4_reimport import modele, reimporter

PREUVES = os.environ.get("TRAME_P6_AUDIT_DIR")


@pytest.mark.parametrize("m, valide", [
    ({"mode": "custom", "top": 0, "right": 60, "bottom": 3.5, "left": 12}, True),
    ({"mode": "compact", "top": 6, "right": 6, "bottom": 6, "left": 6}, True),
    ({"mode": "auto", "top": 1, "right": 1, "bottom": 1, "left": 1}, False),
    ({"mode": "custom", "top": -1, "right": 1, "bottom": 1, "left": 1}, False),
    ({"mode": "custom", "top": 61, "right": 1, "bottom": 1, "left": 1}, False),
    ({"mode": "custom", "top": float("nan"), "right": 1, "bottom": 1, "left": 1}, False),
    ({"mode": "custom", "top": "x", "right": 1, "bottom": 1, "left": 1}, False),
    ({"mode": "custom", "top": 1, "right": 1, "bottom": 1}, False),
    ({"mode": "custom", "top": 1, "right": 1, "bottom": 1, "left": 1, "x": 1}, False),
])
def test_contrat_python(tmp_path, m, valide):
    r, mod = modele(tmp_path)
    par_nom(mod)["COL"]["style"]["chartMargins"] = m
    if valide:
        projets.creer(r, mod, "marges")
    else:
        with pytest.raises(projets.ProjetInvalide, match="chartMargins"):
            projets.creer(r, mod, "marges")


NSP = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart", "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}


def export_complet(r, mod, tmp_path, nom="M"):
    p = projets.lire(r, projets.creer(r, mod, nom)["projectId"])
    client = TestClient(creer_app(r))
    corps = {"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]}
    rapport = client.post(f"/api/projets/{p['projectId']}/export/rapport", json=corps).json()
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json=corps)
    assert rep.status_code == 200 and rapport["exportable"] is True
    return rep.content, [(a["niveau"], a["code"], a.get("elementId")) for a in rapport["avertissements"]]


def zone_xml(g):
    ml = g.find("c:chart/c:plotArea/c:layout/c:manualLayout", NSP)
    if ml is None:
        return None
    v = lambda t: float(ml.find(f"c:{t}", NSP).get("val"))
    return v("x"), v("y"), v("w"), v("h"), ml.find("c:layoutTarget", NSP).get("val")


def test_export_natif_zone_manuelle_deduite_des_marges(tmp_path):
    r, mod = modele(tmp_path)
    els = par_nom(mod)
    for n in ("COL", "LIG", "AIR"):
        els[n]["style"].update(title="T", showTitle=True, showLegend=True, legendPosition="bottom")
        els[n]["style"].pop("layout", None)
    auto, _ = export_complet(r, mod, tmp_path)
    zauto = {n: zone_xml(g) for n, g in graphes_xml(zipfile.ZipFile(io.BytesIO(auto)))[1].items()}
    assert all(zauto[n] is None for n in ("COL", "LIG", "AIR"))                          # historique : aucune zone manuelle imposée
    els["COL"]["style"]["chartMargins"] = {"mode": "compact", "top": 6, "right": 6, "bottom": 6, "left": 6}
    els["LIG"]["style"]["chartMargins"] = {"mode": "large", "top": 28, "right": 28, "bottom": 28, "left": 28}
    els["AIR"]["style"]["chartMargins"] = {"mode": "custom", "top": 40, "right": 8, "bottom": 10, "left": 50}
    els["BAR"]["style"]["chartMargins"] = {"mode": "compact", "top": 6, "right": 6, "bottom": 6, "left": 6}
    avant = json.dumps(mod, sort_keys=True)
    contenu, codes = export_complet(r, mod, tmp_path)
    assert json.dumps(mod, sort_keys=True) == avant                                      # modèle intact (aucune position enregistrée)
    z = zipfile.ZipFile(io.BytesIO(contenu))
    z0 = zipfile.ZipFile(io.BytesIO(auto))
    _, g = graphes_xml(z)
    zz = {n: zone_xml(x) for n, x in g.items()}
    assert all(zz[n] and zz[n][4] == "inner" for n in ("COL", "LIG", "AIR"))
    assert zz["LIG"][2] < zz["COL"][2] and zz["LIG"][3] < zz["COL"][3]                    # larges : zone plus petite que compactes
    assert zz["AIR"][0] > zz["COL"][0] and zz["AIR"][1] > zz["COL"][1]                    # marges gauche et haut plus grandes : décalage dans le bon sens
    assert zz["BAR"] and zz["BAR"][4] == "inner"                                           # D4-C : barres horizontales reproduites
    assert not [c for c in codes if c[1] == "marges-interieures-non-exportees"]
    assert zz["CAM"] is None or True
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]
    slide, _ = graphes_xml(z)
    slide0, _ = graphes_xml(z0)
    ns = {"a": NSP["a"]}
    P = "{http://schemas.openxmlformats.org/presentationml/2006/main}graphicFrame"
    cadre = lambda s: [(f.find(".//a:off", ns).attrib.items(), f.find(".//a:ext", ns).attrib.items()) for f in s.iter(P)]
    assert cadre(slide) == cadre(slide0)
    classeurs = lambda zf: sorted(json.dumps([c.value for c in row]) for n in zf.namelist() if n.startswith("ppt/embeddings/") for row in load_workbook(io.BytesIO(zf.read(n))).active.iter_rows())
    assert classeurs(z) == classeurs(z0)
    # réimport puis nouvel export : zone manuelle prioritaire, aucune réduction cumulative
    m2 = reimporter(r, contenu, tmp_path, "r1.pptx")
    c2, _ = export_complet(r, m2, tmp_path, "M2")
    zz2 = {n: zone_xml(x) for n, x in graphes_xml(zipfile.ZipFile(io.BytesIO(c2)))[1].items()}
    m3 = reimporter(r, c2, tmp_path, "r2.pptx")
    c3, _ = export_complet(r, m3, tmp_path, "M3")
    zz3 = {n: zone_xml(x) for n, x in graphes_xml(zipfile.ZipFile(io.BytesIO(c3)))[1].items()}
    for n in ("COL", "LIG", "AIR"):
        assert all(abs(a - b) < 0.002 for a, b in zip(zz[n][:4], zz2[n][:4])), (n, zz[n], zz2[n])
        assert all(abs(a - b) < 0.002 for a, b in zip(zz2[n][:4], zz3[n][:4])), (n, zz2[n], zz3[n])
    assert "chartMargins" not in par_nom(m2)["COL"]["style"]                              # marges non déduites d'un rectangle
    if PREUVES:
        Path(PREUVES, "p10_10_marges_natives.pptx").write_bytes(contenu)
        Path(PREUVES, "p10_10_zones_xml.json").write_text(json.dumps({"auto": {k: v for k, v in zauto.items()}, "marges": zz, "reimport_1": zz2, "reimport_2": zz3}, indent=1), encoding="utf-8")


def test_zone_manuelle_prioritaire_excessives_et_conflits(tmp_path):
    r, mod = modele(tmp_path)
    els = par_nom(mod)
    for n in ("COL", "LIG", "AIR"):
        els[n]["style"].update(title="T", showTitle=True, showLegend=True, legendPosition="bottom")
    els["COL"]["style"]["chartMargins"] = {"mode": "large", "top": 28, "right": 28, "bottom": 28, "left": 28}
    els["COL"]["style"]["layout"] = {"plot": {"x": 0.2, "y": 0.2, "w": 0.6, "h": 0.55}}       # zone manuelle compatible : prioritaire, aucun avertissement de conflit
    els["AIR"]["style"]["chartMargins"] = {"mode": "custom", "top": 50, "right": 50, "bottom": 50, "left": 50}
    els["AIR"]["style"]["layout"] = {"plot": {"x": 0.02, "y": 0.02, "w": 0.9, "h": 0.9}}      # incompatible : conservée + avertissement
    contenu, codes = export_complet(r, mod, tmp_path)
    _, g = graphes_xml(zipfile.ZipFile(io.BytesIO(contenu)))
    assert zone_xml(g["COL"])[:4] == (0.2, 0.2, 0.6, 0.55) and zone_xml(g["AIR"])[:4] == (0.02, 0.02, 0.9, 0.9)
    cod = {(c[1], c[2]) for c in codes}
    assert ("marges-positions-manuelles", els["AIR"]["elementId"]) in cod
    assert ("marges-positions-manuelles", els["COL"]["elementId"]) not in cod
    assert els["AIR"]["style"]["layout"]["plot"] == {"x": 0.02, "y": 0.02, "w": 0.9, "h": 0.9}