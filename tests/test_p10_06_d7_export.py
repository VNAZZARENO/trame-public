"""P10-06 D7 — export PowerPoint : la zone de tracé reste exploitable quand le titre et la description sont trop gros ; graphique natif,
données intactes ; le composant masqué n'est pas écrit (description : pas de userShapes). Données synthétiques."""
import io
import zipfile

from lxml import etree

from test_p10_01_composants_graphiques import NS, par_nom, exporter, graphes_xml
from test_p10_06_d4_reimport import modele


def plot_layout(chart):
    ml = chart.find("c:chart/c:plotArea/c:layout/c:manualLayout", NS)
    return None if ml is None else {etree.QName(n).localname: float(n.get("val")) for n in ml if n.get("val") is not None and etree.QName(n).localname in ("x", "y", "w", "h")}


def test_d7_zone_de_trace_exploitable_dans_l_export(tmp_path):
    r, m = modele(tmp_path)
    els = par_nom(m)
    for nom, (w, h, ts, ds) in {"COL": (120, 100, 30, 35), "LIG": (240, 200, 18, 12), "BAR": (240, 200, 40, 35), "CAM": (120, 100, 35, 45)}.items():
        els[nom]["layout"].update(width=w / 960, height=h / 540)
        els[nom]["style"].update(showLegend=False, title="Titre de test", showTitle=True, titleStyle={"fontSizePt": ts},
                                 description={"show": True, "text": "Description de test assez longue pour plusieurs lignes", "position": "bottom", "style": {"fontSizePt": ds}})
        els[nom].pop("layoutManual", None)
        els[nom]["style"].pop("layout", None)
    z = zipfile.ZipFile(io.BytesIO(exporter(r, m)))
    _, graphes = graphes_xml(z)
    for nom, (attendu_desc) in {"COL": False, "LIG": True, "BAR": False, "CAM": False}.items():
        g = graphes[nom]
        pl = plot_layout(g)
        if pl is not None:   # disposition manuelle écrite : zone intérieure réelle, dans le graphique
            assert pl["w"] >= 0.2 and pl["h"] >= 0.2 and pl["x"] >= 0 and pl["y"] >= 0 and pl["x"] + pl["w"] <= 1.0001 and pl["y"] + pl["h"] <= 1.0001, (nom, pl)
        assert (g.find("c:userShapes", NS) is not None) == attendu_desc, nom                                  # composant masqué : non écrit
        assert len(list(g.iter("{%s}ser" % NS["c"]))) >= 1 and not [n for n in z.namelist() if n.startswith("ppt/media/")]   # natif, aucune image
    assert [n for n in z.namelist() if n.startswith("ppt/embeddings/")]
