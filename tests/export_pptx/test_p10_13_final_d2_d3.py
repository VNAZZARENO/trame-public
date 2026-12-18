"""P10-13 clôture — D2 (lignes intermédiaires temporelles non garanties : jamais écrites, réglage conservé, diagnostic) et D3 (simplifications du
quadrillage importé signalées, jamais silencieuses). Fichiers PowerPoint EXTERNES synthétiques écrits à la main."""
import copy

import pytest
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.oxml.ns import qn
from pptx.util import Inches
from fastapi.testclient import TestClient

from test_p10_11_d3_d5_export import graphe, export_complet
from test_p10_12_d1_d4_import import importer_fichier, exporter, reglages
from test_p10_13_quadrillage_export import modele, axes, trait, Y_FIXE, PTS
from trame import projets
from trame_api import creer_app


def codes(r, m):
    p = projets.creer(r, m, "D2")
    rap = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export/rapport", json={"revision": p["trame"]["revision"]}).json()
    return {a["code"] for a in rap.get("avertissements", []) + rap.get("informations", []) + rap.get("infos", [])} | {str(rap)}


@pytest.mark.parametrize("axe_x,pts", [
    ({"timeScale": "time", "ticks": {"majorStep": 1, "majorUnit": "months", "minorStep": 15, "minorUnit": "days"}}, [("2026-01-31", 1.0), ("2026-02-28", 2.0), ("2026-03-31", 3.0), ("2026-04-30", 2.5)]),
    ({"timeScale": "time"}, [(f"2026-01-{d:02d}", float(d)) for d in range(1, 15)]),                                         # quotidiennes
    ({"timeScale": "time"}, [("2026-01-02", 1.0), ("2026-01-09", 2.0), ("2026-03-30", 3.0), ("2026-04-01", 2.5)]),           # irrégulières
    ({"timeScale": "time", "show": False}, PTS),                                                                              # axe masqué
])
def test_d2_aucune_intermediaire_temporelle_ecrite_reglage_conserve(tmp_path, axe_x, pts):
    r, m, ch = modele(tmp_path, "line", {"category": {"show": True, "minor": True}}, axe_x=axe_x, series=[pts])
    d = axes(export_complet(r, m)[0])["dateAx"]
    assert trait(d, "majorGridlines") is not None and trait(d, "minorGridlines") is None
    assert ch["style"]["gridlines"]["category"] == {"show": True, "minor": True}                                             # réglage conservé
    assert "quadrillage-intermediaire-indisponible" in codes(r, m)


def test_d2_dates_par_observation_et_pair_signales(tmp_path):
    r, m, ch = modele(tmp_path, "column", {"category": {"show": True, "every": 2, "minor": True}})
    assert "quadrillage-intermediaire-indisponible" in codes(r, m)
    r, m, ch = modele(tmp_path, "column", {"category": {"show": True, "minor": True}})                                       # dates par observation
    assert "quadrillage-intermediaire-indisponible" in codes(r, m)
    r, m, ch = modele(tmp_path, "column", {"category": {"show": True}})
    assert "quadrillage-intermediaire-indisponible" not in codes(r, m)                                                       # rien d'inutile


# ------------------------------------------------------------------------------------------------------------------- D3
def externe(tmp_path, nom, majeur, mineur):
    """Graphique colonnes externe ; majeur / mineur = None ou (couleur RRGGBB, largeur EMU, alpha | None) pour l'axe des valeurs."""
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    d = CategoryChartData()
    d.categories = ["A", "B", "C", "D"]
    d.add_series("S", (1, 2, 3, 4))
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1), Inches(6), Inches(4), d)
    va = gf.chart._chartSpace.xpath(".//c:valAx")[0]
    pos = va.find(qn("c:axPos"))
    for tag in ("c:majorGridlines", "c:minorGridlines"):
        e = va.find(qn(tag))
        if e is not None:
            va.remove(e)
    for tag, spec in (("c:minorGridlines", mineur), ("c:majorGridlines", majeur)):
        if spec is None:
            continue
        g = etree.Element(qn(tag))
        sp = etree.SubElement(g, qn("c:spPr"))
        ln = etree.SubElement(sp, qn("a:ln"), w=str(spec[1]))
        c = etree.SubElement(etree.SubElement(ln, qn("a:solidFill")), qn("a:srgbClr"), val=spec[0])
        if spec[2]:
            etree.SubElement(c, qn("a:alpha"), val=str(spec[2]))
        pos.addnext(g)
    f = tmp_path / f"{nom}.pptx"
    prs.save(f)
    return f


ROUGE, BLEU = ("C00000", 9525, None), ("0000C0", 9525, None)


@pytest.mark.parametrize("nom,majeur,mineur,attendu", [
    ("principales", ROUGE, None, None),
    ("memes_styles", ROUGE, ROUGE, None),
    ("secondaires_seules", None, BLEU, "secondaire indépendant"),
    ("couleurs_differentes", ROUGE, BLEU, "styles distincts"),
    ("epaisseurs_differentes", ROUGE, ("C00000", 19050, None), "styles distincts"),
    ("transparences_differentes", ROUGE, ("C00000", 9525, 40000), "styles distincts"),
])
def test_d3_diagnostics_au_reimport(tmp_path, nom, majeur, mineur, attendu):
    r = reglages(tmp_path)
    _, (ch,) = importer_fichier(r, externe(tmp_path, nom, majeur, mineur))
    if attendu is None:
        assert "Attention" not in ch["description"], ch["description"]                       # configuration représentable : aucun avertissement inutile
    else:
        assert attendu in ch["description"] and "Attention" in ch["description"], ch["description"]
    if nom == "principales":
        assert ch["style"]["showGridlines"] is True and ch["style"]["gridlines"]["value"] == {"color": "#C00000"}
    if nom == "couleurs_differentes":
        assert ch["style"]["gridlines"]["value"]["color"] == "#C00000"                        # apparence des principales conservée
    if nom == "secondaires_seules":
        assert ch["style"]["showGridlines"] is False                                          # aucune ligne inventée
    assert [p["y"] for p in ch["content"]["series"][0]["cachedPoints"]] == [1.0, 2.0, 3.0, 4.0]   # données intactes


def test_d3_export_trame_puis_reimport_sans_avertissement(tmp_path):
    grille = {"value": {"minor": True, "color": "#D05B5B", "widthPt": 1.5, "dash": "dash", "intensity": "medium"}, "category": {"show": True, "color": "#2F6FD0"}}
    r, m, _ = modele(tmp_path, "column", grille)
    _, (ch,) = importer_fichier(r, exporter(r, m, tmp_path, "ar"))
    assert "Attention" not in ch["description"] and ch["style"]["gridlines"]["value"]["minor"] is True
