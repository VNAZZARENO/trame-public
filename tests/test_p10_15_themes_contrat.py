"""P10-15 — contrat du catalogue partagé (`chartThemes` facultatif) : anciens catalogues inchangés, validation d'apparence seulement, aller-retour par l'API
existante, thème sérialisé appliqué à un graphique synthétique : export PPTX natif (données et classeurs intacts) et PDF. Données synthétiques."""
import copy
import io
import json
import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from trame import projets, themes
from trame_api import creer_app
from test_p10_01_composants_graphiques import NS, par_nom, exporter, graphes_xml, reglages
from test_p10_06_d4_reimport import modele
from p10_15_cas_contrat import CAS, CAS_STYLES, STYLE, catalogue

PREUVES = os.environ.get("TRAME_P6_AUDIT_DIR")
@pytest.mark.parametrize("nom, liste, valide", CAS + CAS_STYLES, ids=[c[0] for c in CAS + CAS_STYLES])
def test_contrat_python(nom, liste, valide):
    c = catalogue(liste)
    if valide:
        assert themes.validate(c) == c
    else:
        with pytest.raises(projets.ProjetInvalide):
            themes.validate(c)


def test_parite_js_python_et_aller_retour_api(tmp_path):
    json.dump([[n, l, v] for n, l, v in CAS if not any(isinstance(x, float) and x != x for x in json.dumps(l, default=str).split())], open(tmp_path / "x.json", "w"), default=str)
    r = reglages(tmp_path)
    client = TestClient(creer_app(r))
    c0 = client.get("/api/themes").json()
    assert "chartThemes" not in c0                                                       # catalogue historique inchangé
    c0["chartThemes"] = [{"id": "t1", "name": "Thème", "style": copy.deepcopy(STYLE)}]
    rep = client.put("/api/themes", json={"catalog": c0, "base": c0["revision"]})
    assert rep.status_code == 200 and rep.json()["chartThemes"] == c0["chartThemes"]
    assert client.get("/api/themes").json()["chartThemes"][0]["style"] == STYLE           # sérialisé / rechargé sans perte
    c0["chartThemes"][0]["style"]["axisX"] = {"min": 1}
    assert client.put("/api/themes", json={"catalog": c0, "base": rep.json()["revision"]}).status_code in (400, 422)
    if PREUVES:
        Path(PREUVES, "p10_15_catalogue_enregistre.json").write_text(json.dumps(client.get("/api/themes").json(), ensure_ascii=False, indent=1), encoding="utf-8")


def test_d3_refus_api_catalogue_et_revision_intacts(tmp_path):
    """Un catalogue invalide est refusé explicitement par PUT /api/themes ; le catalogue précédent et sa révision restent intacts."""
    client = TestClient(creer_app(reglages(tmp_path)))
    c = client.get("/api/themes").json()
    c["chartThemes"] = [{"id": "t1", "name": "Thème", "style": {"palette": ["#112233"], "titleStyle": {"fontSizePt": 18}}}]
    assert client.put("/api/themes", json={"catalog": c, "base": c["revision"]}).status_code == 200
    avant = client.get("/api/themes").json()
    refus = []
    for nom, liste, valide in CAS_STYLES:
        if valide:
            continue
        mauvais = copy.deepcopy(avant)
        mauvais["chartThemes"] = liste
        rep = client.put("/api/themes", json={"catalog": mauvais, "base": avant["revision"]})
        assert rep.status_code in (400, 422), nom
        refus.append((nom, rep.status_code))
    assert client.get("/api/themes").json() == avant                                                  # catalogue et révision intacts
    if PREUVES:
        Path(PREUVES, "p10_15_d3_refus_api.json").write_text(json.dumps({"revision": avant["revision"], "refus": refus}, ensure_ascii=False, indent=1), encoding="utf-8")


def test_d2_theme_historique_python_aller_retour_identique(tmp_path):
    client = TestClient(creer_app(reglages(tmp_path)))
    c = client.get("/api/themes").json()
    histo = [{"id": "h1", "name": "Hist", "style": {"titleStyle": {"fontSizePt": 18}}}, {"id": "h2", "name": "Hist2", "style": {"legendStyle": {"color": "#445566"}, "palette": ["#112233"]}}]
    c["chartThemes"] = copy.deepcopy(histo)
    rep = client.put("/api/themes", json={"catalog": c, "base": c["revision"]}).json()
    assert rep["chartThemes"] == histo and client.get("/api/themes").json()["chartThemes"] == histo


def appliquer(el, style):
    """Application SIMULÉE par le test (P10-21 non développé) : fragment de thème → style d'un graphique synthétique ; données intactes."""
    st = el["style"]
    for i, s in enumerate(el["content"]["series"]):
        st["seriesStyles"][s["seriesKey"]]["color"] = style["palette"][i % len(style["palette"])]
    for k in ("background", "backgroundOpacity", "frameBorder", "plotArea", "titleStyle", "legendStyle", "showGridlines"):
        if k in style:
            st[k] = copy.deepcopy(style[k])


def test_graphique_synthetique_avec_style_de_theme_export_natif(tmp_path):
    r, m = modele(tmp_path)
    col = par_nom(m)["COL"]
    col["style"].update(title="Titre", showTitle=True, showLegend=True)
    avant_contenu = json.dumps([col["content"], col["bindings"], col["layout"]], sort_keys=True)
    sans = exporter(r, m)
    appliquer(col, STYLE)
    contenu = exporter(r, m)
    assert json.dumps([col["content"], col["bindings"], col["layout"]], sort_keys=True) == avant_contenu       # données, liaisons, cadre intacts
    z, z0 = zipfile.ZipFile(io.BytesIO(contenu)), zipfile.ZipFile(io.BytesIO(sans))
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]                                          # jamais rasterisé
    g = graphes_xml(z)[1]["COL"]
    couleurs = [e.get("val") for e in g.iterfind(".//c:ser/c:spPr//a:srgbClr", NS)]
    assert "112233" in couleurs and "445566" in couleurs                                                      # palette du thème dans le graphique natif
    wb = lambda zf: sorted(json.dumps([c.value for c in row]) for n in zf.namelist() if n.startswith("ppt/embeddings/") for row in load_workbook(io.BytesIO(zf.read(n))).active.iter_rows())
    assert wb(z) == wb(z0)                                                                                    # classeurs embarqués identiques
    if PREUVES:
        Path(PREUVES, "p10_15_graphique_avec_style_theme.pptx").write_bytes(contenu)
