"""P10-13 — export PowerPoint NATIF du quadrillage et réimport. Oracle : XML du graphique (c:majorGridlines / c:minorGridlines rattachés au
VRAI axe, a:ln couleur / épaisseur / a:alpha / a:prstDash, c:tickMarkSkip, c:minorUnit), classeur embarqué et caches comparés avec / sans
personnalisation, parcours PPTX → import → export → réimport, fichier PowerPoint externe synthétique. Les réglages des axes ne changent pas."""
import copy
import json

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches

from test_p10_11_d3_d5_export import graphe, cache, export_complet, classeur
from test_p10_12_d1_d4_import import importer_fichier, exporter, reglages, C
from trame import poc2
from trame_api import creer_app

PTS = [(f"2026-0{m}-01", float(m) - 0.5) for m in range(1, 7)]
Y_FIXE = {"show": True, "title": None, "min": 0, "max": 6, "format": {"kind": "number", "decimals": 0, "currency": None}, "ticks": {"majorStep": 1, "minorMode": "none"}}


def modele(tmp, genre="line", grille=None, axe_y=None, montrer=True, axe_x=None, series=None):
    r, m, ch = graphe(tmp, series or [PTS], {"timeScale": "index", "labelFormat": "monthYear", **(axe_x or {})}, genre, nom="q")
    ch["style"]["axisY"] = copy.deepcopy(axe_y or Y_FIXE)
    ch["style"]["showGridlines"] = montrer
    if grille is not None:
        ch["style"]["gridlines"] = grille
    return r, m, ch


def axes(xml):
    return {t: xml.xpath(f".//c:plotArea/c:{t}")[0] for t in ("catAx", "valAx", "dateAx") if xml.xpath(f".//c:plotArea/c:{t}")}


def trait(ax, tag):
    g = ax.find(C + tag)
    if g is None:
        return None
    ln = g.find(f"{C}spPr/{{http://schemas.openxmlformats.org/drawingml/2006/main}}ln")
    a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    clr = ln.find(f"{a}solidFill/{a}srgbClr")
    alpha = clr.find(f"{a}alpha")
    dash = ln.find(f"{a}prstDash")
    return {"w": int(ln.get("w")), "couleur": clr.get("val"), "alpha": None if alpha is None else int(alpha.get("val")), "tirets": None if dash is None else dash.get("val")}


def test_defaut_xml_historique_inchange(tmp_path):
    r, m, _ = modele(tmp_path)
    xml, _ = export_complet(r, m)
    a = axes(xml)
    assert trait(a["valAx"], "majorGridlines") == {"w": 9525, "couleur": "E4E7EC", "alpha": None, "tirets": None}   # 0,75 pt, gris, plein, continu
    assert trait(a["valAx"], "minorGridlines") is None and trait(a["catAx"], "majorGridlines") is None
    assert a["valAx"].xpath("c:minorUnit") == [] and a["catAx"].xpath("c:tickMarkSkip") == []


@pytest.mark.parametrize("genre,pos_cat,pos_val", [("line", "b", "l"), ("column", "b", "l"), ("bar", "l", "b"), ("area", "b", "l")])
def test_directions_rattachees_au_vrai_axe(tmp_path, genre, pos_cat, pos_val):
    cas = [(True, None, (True, False)), (False, {"category": {"show": True}}, (False, True)), (True, {"category": {"show": True}}, (True, True)), (False, None, (False, False))]
    for montrer, grille, (val, cat) in cas:
        r, m, _ = modele(tmp_path, genre, grille, montrer=montrer)
        a = axes(export_complet(r, m)[0])
        assert a["catAx"].xpath("c:axPos/@val") == [pos_cat] and a["valAx"].xpath("c:axPos/@val") == [pos_val]
        assert (trait(a["valAx"], "majorGridlines") is not None, trait(a["catAx"], "majorGridlines") is not None) == (val, cat), (genre, montrer, grille)


def test_styles_independants_par_axe(tmp_path):
    grille = {"value": {"color": "#D05B5B", "widthPt": 1.5, "dash": "dash", "intensity": "medium"},
              "category": {"show": True, "color": "#2F6FD0", "widthPt": 0.5, "dash": "dot", "intensity": "light"}}
    r, m, _ = modele(tmp_path, "column", grille)
    a = axes(export_complet(r, m)[0])
    assert trait(a["valAx"], "majorGridlines") == {"w": 19050, "couleur": "D05B5B", "alpha": 65000, "tirets": "dash"}
    assert trait(a["catAx"], "majorGridlines") == {"w": 6350, "couleur": "2F6FD0", "alpha": 35000, "tirets": "sysDot"}


def test_espacement_categories_et_libelles_inchanges(tmp_path):
    pts = [(f"C{i}", float(i)) for i in range(1, 25)]                                              # 24 catégories : libellés espacés (tickLblSkip)
    r, m, ch = modele(tmp_path, "column", None, series=[pts])
    ch["content"]["xKind"] = "category"
    ch["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "text", "decimals": 0, "currency": None}}
    sans = axes(export_complet(r, m)[0])["catAx"]
    lbl = sans.xpath("c:tickLblSkip/@val")
    for n in (1, 2, 3):
        ch["style"]["gridlines"] = {"category": {"show": True, "every": n, "minor": True}}
        a = axes(export_complet(r, m)[0])["catAx"]
        assert a.xpath("c:tickLblSkip/@val") == lbl, "les libellés de l'axe ne changent pas"
        assert a.xpath("c:tickMarkSkip/@val") == ([str(n)] if (n > 1 or lbl) else []), (n, a.xpath("c:tickMarkSkip/@val"))
        assert a.xpath("c:majorTickMark/@val") == ["none"]                                         # marques invisibles : aucune graduation visible modifiée
        assert (trait(a, "minorGridlines") is not None) == (n % 2 == 1), n                          # N pair : PowerPoint n'en trace aucune (mesuré)


def test_lignes_intermediaires_fideles_et_marques_independantes(tmp_path):
    # principal fixé, aucune marque secondaire : c:minorGridlines + c:minorUnit = 0,5 ; c:minorTickMark reste « none »
    r, m, ch = modele(tmp_path, "line", {"value": {"minor": True}})
    v = axes(export_complet(r, m)[0])["valAx"]
    assert trait(v, "minorGridlines") is not None and v.xpath("c:minorUnit/@val") == ["0.5"] and v.xpath("c:minorTickMark/@val") == ["none"]
    # marques secondaires personnalisées 0,25 : même intervalle pour les lignes intermédiaires
    ch["style"]["axisY"]["ticks"] = {"majorStep": 1, "minorMode": "custom", "minorStep": 0.25}
    v = axes(export_complet(r, m)[0])["valAx"]
    assert trait(v, "minorGridlines") is not None and v.xpath("c:minorUnit/@val") == ["0.25"] and v.xpath("c:minorTickMark/@val") == ["out"]
    # principal automatique sans secondaire : P11-30 écrit l'intervalle principal résolu par TRAME ; aucun intermédiaire ni unité secondaire
    ch["style"]["axisY"] = {**Y_FIXE, "min": None, "max": None, "ticks": {"minorMode": "none"}}
    v = axes(export_complet(r, m)[0])["valAx"]
    assert trait(v, "minorGridlines") is None and v.xpath("c:minorUnit") == [] and len(v.xpath("c:majorUnit")) == 1
    # marques secondaires activées SANS lignes intermédiaires : aucune ligne intermédiaire
    ch["style"]["axisY"] = {**Y_FIXE, "ticks": {"majorStep": 1, "minorMode": "auto"}}
    ch["style"]["gridlines"] = {}
    v = axes(export_complet(r, m)[0])["valAx"]
    assert trait(v, "minorGridlines") is None and v.xpath("c:minorTickMark/@val") == ["out"]


def test_axe_de_dates_et_nuage(tmp_path):
    r, m, ch = modele(tmp_path, "line", {"category": {"show": True, "minor": True}}, axe_x={"timeScale": "time"})
    d = axes(export_complet(r, m)[0])["dateAx"]
    assert trait(d, "majorGridlines") is not None and trait(d, "minorGridlines") is None             # pas d'intervalle secondaire X : pas d'intermédiaires
    ch["style"]["axisX"]["ticks"] = {"majorStep": 1, "majorUnit": "months", "minorStep": 15, "minorUnit": "days"}
    d = axes(export_complet(r, m)[0])["dateAx"]
    assert trait(d, "minorGridlines") is None and d.xpath("c:minorUnit/@val") == ["15"]            # P10-13 (D2) : intermédiaires temporelles désactivées ; marques de l'axe inchangées
    # nuage : X numérique (valAx en bas) avec lignes principales et intermédiaires (intervalles toujours écrits)
    r, m, ch = graphe(tmp_path, [[(float(i), float(i % 3)) for i in range(11)]], {"min": 0, "max": 10, "ticks": {"majorStep": 2}}, "scatter", nom="n", kind="number")
    ch["style"]["gridlines"] = {"category": {"show": True, "minor": True, "color": "#1F9A87"}}
    xml, _ = export_complet(r, m)
    vx = [a for a in xml.xpath(".//c:valAx") if a.xpath("c:axPos/@val") == ["b"]][0]
    assert trait(vx, "majorGridlines")["couleur"] == "1F9A87" and trait(vx, "minorGridlines") is not None and vx.xpath("c:minorUnit/@val") == ["1.0"]


def test_integrite_classeur_caches_et_axes(tmp_path):
    r, m, ch = modele(tmp_path, "column")
    xml0, blob0 = export_complet(r, m)
    ch["style"]["gridlines"] = {"value": {"minor": True, "color": "#3B2C9E", "dash": "dash"}, "category": {"show": True, "every": 2, "minor": True}}
    xml1, blob1 = export_complet(r, m)
    assert classeur(blob0) == classeur(blob1)                                                       # classeur embarqué identique
    assert cache(xml0, 0, "val") == cache(xml1, 0, "val") and cache(xml0, 0, "cat") == cache(xml1, 0, "cat")
    v0, v1 = axes(xml0)["valAx"], axes(xml1)["valAx"]
    for p in ("c:scaling/c:min/@val", "c:scaling/c:max/@val", "c:majorUnit/@val", "c:numFmt/@formatCode", "c:minorTickMark/@val", "c:delete/@val"):
        assert v0.xpath(p) == v1.xpath(p), p                                                        # axe des valeurs inchangé


def test_aller_retour_trame_puis_fichier_externe(tmp_path):
    grille = {"value": {"minor": True, "color": "#D05B5B", "widthPt": 1.5, "dash": "dash", "intensity": "medium"},
              "category": {"show": True, "every": 3, "minor": True, "dash": "dot", "intensity": "light"}}
    texte = [(f"Fonds {c}", y) for c, (_, y) in zip("ABCDEF", PTS)]
    r, m, ch = modele(tmp_path, "column", grille, series=[texte])
    ch["content"]["xKind"] = "category"
    ch["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "text", "decimals": 0, "currency": None}}
    axes_avant = json.dumps([ch["style"]["axisX"], ch["style"]["axisY"]], sort_keys=True)
    m1, (c1,) = importer_fichier(r, exporter(r, m, tmp_path, "ar1"))
    assert c1["style"]["gridlines"] == grille and c1["style"]["showGridlines"] is True
    assert c1["style"]["axisY"]["ticks"] == {"majorStep": 1.0, "minorMode": "none"}                 # l'intervalle des lignes intermédiaires ne devient pas une marque
    m2, (c2,) = importer_fichier(r, exporter(r, m1, tmp_path, "ar2"))
    assert c2["style"]["gridlines"] == grille and [p["y"] for p in c2["content"]["series"][0]["cachedPoints"]] == [y for _, y in PTS]
    # dates écrites comme dates (axe de dates pour PowerPoint) : « toutes les N » et intermédiaires ni écrits ni relus (non fidèles, mesuré)
    r, m, _ = modele(tmp_path, "column", grille)
    a = axes(export_complet(r, m)[0])["catAx"]
    assert trait(a, "majorGridlines") is not None and trait(a, "minorGridlines") is None and a.xpath("c:tickMarkSkip/@val") != ["2"]
    assert json.dumps([ch["style"]["axisX"], ch["style"]["axisY"]], sort_keys=True) == axes_avant
    # défaut : aucun objet gridlines créé au réimport (ancien rendu exact)
    r, m, _ = modele(tmp_path, "line")
    _, (c3,) = importer_fichier(r, exporter(r, m, tmp_path, "ar3"))
    assert "gridlines" not in c3["style"] and c3["style"]["showGridlines"] is True
    # fichier PowerPoint EXTERNE synthétique : quadrillages et traits écrits à la main
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    d = CategoryChartData()
    d.categories = ["A", "B", "C", "D"]
    d.add_series("S", (1, 2, 3, 4))
    ch_ext = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1), Inches(6), Inches(4), d).chart
    ch_ext.category_axis.has_major_gridlines = True
    ch_ext.value_axis.has_minor_gridlines = True
    lg = ch_ext.value_axis.major_gridlines.format.line
    from pptx.dml.color import RGBColor
    from pptx.enum.dml import MSO_LINE_DASH_STYLE
    from pptx.util import Pt
    lg.color.rgb, lg.width, lg.dash_style = RGBColor(0x1F, 0x9A, 0x87), Pt(1), MSO_LINE_DASH_STYLE.ROUND_DOT
    f = tmp_path / "externe.pptx"
    prs.save(f)
    _, (c4,) = importer_fichier(r, f)
    assert c4["style"]["showGridlines"] is True and c4["style"]["gridlines"]["value"] == {"minor": True, "color": "#1F9A87", "widthPt": 1.0, "dash": "dot"}
    assert c4["style"]["gridlines"]["category"] == {"show": True}


def test_contrat_python_et_serveur(tmp_path):
    err = []
    poc2._controler_quadrillage({"value": {"color": "#123456", "widthPt": 1.5, "dash": "dot", "intensity": "light", "minor": True},
                                 "category": {"show": True, "every": 3}}, err.append)
    assert err == []
    for faux in ({"value": {"every": 2}}, {"category": {"every": 0}}, {"category": {"widthPt": 9}}, {"value": {"dash": "x"}}, {"value": {"color": "rouge"}}, {"autre": {}}):
        err = []
        poc2._controler_quadrillage(faux, err.append)
        assert err, faux
    r, m, ch = modele(tmp_path, "line", {"category": {"every": 0}})
    rep = TestClient(creer_app(r)).post("/api/projets", json={"nom": "Q", "auteur": "Test"})
    pid = rep.json()["projectId"]
    proj = TestClient(creer_app(r)).get(f"/api/projets/{pid}").json()
    proj["slides"] = m["slides"]
    rep = TestClient(creer_app(r)).put(f"/api/projets/{pid}", json={"projet": proj, "auteur": "Test", "base": proj["trame"]["revision"]})
    assert rep.status_code == 422 and "gridlines" in rep.text, rep.text                              # serveur : réglage invalide refusé
