"""Phase 3, TASK 30 — import des formes PowerPoint coloriées par le style du thème (p:style : fillRef, lnRef, fontRef).

Convertisseur réel (`conversion.convertir`, sans rendu LibreOffice), PPTX synthétiques sur un dossier temporaire.
Thème par défaut de python-pptx : accent1 = #4F81BD ; fillStyleLst = [aplat phClr, dégradé, dégradé] ;
lnStyleLst[0] = 9 525 EMU, aplat phClr assombri (shade 95 %).
1. Import : remplissage, contour et texte hérités du thème ; styles explicites et a:noFill prioritaires ; dégradé du
   thème jamais changé en aplat ; tirets du thème.
2. Intégrité : un PPTX mêlant formes explicites, ligne, connecteur, zone de texte, tableau et graphique ; aucun objet
   perdu, géométrie et valeurs conservées, formes déjà prises en charge inchangées.
"""
import colorsys

from lxml import etree
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.util import Emu, Pt

from test_formes_t05_22_serveur import PRESETS, _importer
from test_trame import reglages  # noqa: F401 — dossier de données temporaire

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
ACCENT1 = "#4F81BD"


def ombre(hexa, facteur):
    """Convention de Theme.couleur_xml (existante) : shade = luminosité HLS × facteur."""
    r, g, b = (int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return "#" + "".join(f"{round(c * 255):02X}" for c in colorsys.hls_to_rgb(h, l * facteur, s))


def forme(d, nom, i, preset=MSO_SHAPE.RECTANGLE, remplissage_idx="1", contour_idx="1"):
    """Forme telle que PowerPoint l'écrit : couleurs portées par p:style seul (spPr sans remplissage ni contour)."""
    f = d.shapes.add_shape(preset, Emu(300000 + (i % 4) * 2900000), Emu(300000 + (i // 4) * 2100000), Emu(2400000), Emu(1500000))
    f.name = nom
    style = f._element.find(f"{P}style")
    style.find(f"{A}fillRef").set("idx", remplissage_idx)
    style.find(f"{A}lnRef").set("idx", contour_idx)
    return f


def par_nom(els):
    sortie = {}
    for e in els:
        sortie.setdefault(e["name"], []).append(e)
    return sortie


def test_import_styles_du_theme_explicites_nofill_et_degrade(reglages, tmp_path):  # noqa: F811
    def construire(d):
        f = forme(d, "Thème", 0)
        f.text_frame.text = "Texte du thème"                                    # fontRef lt1 : blanc
        f = forme(d, "Explicite", 1)
        f.fill.solid()
        f.fill.fore_color.rgb = RGBColor(0x24, 0x52, 0x8F)
        f.line.color.rgb = RGBColor(0x10, 0x18, 0x28)
        f.line.width = Pt(3)
        f.text_frame.text = "Texte explicite"
        f.text_frame.paragraphs[0].runs[0].font.color.rgb = RGBColor(0x96, 0x17, 0x4B)
        forme(d, "Sans remplissage", 2).fill.background()                     # a:noFill explicite, contour du thème
        forme(d, "Sans contour", 3, MSO_SHAPE.DIAMOND).line.fill.background()   # a:ln/a:noFill explicite
        forme(d, "Dégradé du thème", 4, remplissage_idx="3")                    # fillStyleLst[2] = dégradé
        f = forme(d, "Tirets du thème", 5, MSO_SHAPE.RIGHT_ARROW)
        etree.SubElement(etree.SubElement(f._element.spPr, f"{A}ln"), f"{A}prstDash").set("val", "dash")
        forme(d, "Aucun style", 6, remplissage_idx="0", contour_idx="0")        # idx 0 : rien à dessiner
    p, bilan, els = _importer(reglages, tmp_path, construire)
    n = par_nom(els)
    trait = ombre(ACCENT1, 0.95)
    theme = n["Thème"]
    assert [e["kind"] for e in theme] == ["shape", "text"], "forme modifiable + son texte (avant : image non modifiable)"
    assert theme[0]["content"]["shapeType"] == "rect" and theme[0]["detection"]["origin"] == "pptx-import"
    assert (theme[0]["style"]["fill"], theme[0]["style"]["stroke"], theme[0]["style"]["strokeWidthPt"]) == (ACCENT1, trait, 0.75)
    assert theme[1]["style"]["color"] == "#FFFFFF" and theme[1]["content"]["text"] == "Texte du thème"
    explicite = n["Explicite"]
    assert (explicite[0]["style"]["fill"], explicite[0]["style"]["stroke"], explicite[0]["style"]["strokeWidthPt"]) == ("#24528F", "#101828", 3.0)
    assert explicite[1]["style"]["color"] == "#96174B", "couleur explicite du texte prioritaire sur fontRef"
    vide = n["Sans remplissage"][0]
    assert (vide["kind"], vide["style"]["fill"], vide["style"]["stroke"]) == ("shape", None, trait), "a:noFill respecté"
    sans = n["Sans contour"][0]
    assert (sans["content"]["shapeType"], sans["style"]["fill"], sans["style"]["stroke"], sans["style"]["strokeWidthPt"]) == ("diamond", ACCENT1, None, 0)
    tirets = n["Tirets du thème"][0]
    assert (tirets["content"]["shapeType"], tirets["style"]["stroke"], tirets["style"]["strokeDash"]) == ("arrowRight", trait, "dashed")
    # dégradé du thème : jamais un aplat ni une forme sans son remplissage, mais la découpe du rendu (image ; sans rendu
    # ici, comptée perdue) ; idx 0 partout et sans texte : forme invisible, rien à importer, comme avant TASK 30
    assert [e["kind"] for e in n["Dégradé du thème"]] == ["image"] and "Aucun style" not in n
    assert bilan["perdus"] == 1
    assert {e["name"] for e in els if e["kind"] == "shape" and e["style"]["fill"] == ACCENT1} == {"Thème", "Sans contour", "Tirets du thème"}


def test_integrite_objets_geometrie_valeurs_et_formes_deja_prises_en_charge(reglages, tmp_path):  # noqa: F811
    def construire(d):
        for i, (preset, _) in enumerate(PRESETS):                                 # formes explicites déjà prises en charge
            f = d.shapes.add_shape(preset, Emu(200000 + (i % 5) * 2300000), Emu(200000 + (i // 5) * 1300000), Emu(1800000), Emu(1000000))
            f.fill.solid()
            f.fill.fore_color.rgb = RGBColor(0x24, 0x52, 0x8F)
            f.line.color.rgb = RGBColor(0x10, 0x18, 0x28)
            f.rotation = 15 if i == 0 else 0
        d.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Emu(200000), Emu(4300000), Emu(3000000), Emu(4300000)).name = "Ligne"
        zone = d.shapes.add_textbox(Emu(200000), Emu(4500000), Emu(3000000), Emu(500000))
        zone.name, zone.text_frame.text = "Zone de texte", "Texte simple"          # sans p:style : couleur inchangée
        t = d.shapes.add_table(2, 2, Emu(3500000), Emu(4400000), Emu(3000000), Emu(800000)).table
        t.cell(0, 0).text, t.cell(0, 1).text, t.cell(1, 0).text, t.cell(1, 1).text = "Fonds", "Perf.", "ZZ Actions", "4,2"
        donnees = CategoryChartData()
        donnees.categories = ["2025", "2026"]
        donnees.add_series("Encours", (10.5, 12.25))
        d.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Emu(7000000), Emu(4300000), Emu(3000000), Emu(2000000), donnees).name = "Graphe"
        forme(d, "Thème", 7, MSO_SHAPE.CHEVRON)                                   # forme du thème parmi les autres
    p, bilan, els = _importer(reglages, tmp_path, construire)
    assert bilan["perdus"] == 0 and bilan["en_image"] == 0, bilan               # aucun objet perdu ni découpé
    formes_ = [e for e in els if e["kind"] == "shape" and e["content"]["shapeType"] not in ("line", "connector")]
    assert [e["content"]["shapeType"] for e in formes_] == [t for _, t in PRESETS] + ["chevron"]
    for e in formes_[:-1]:                                                       # explicites : exactement comme avant
        assert e["style"] == {"fill": "#24528F", "stroke": "#101828", "strokeWidthPt": 0.75}, e["style"]
    assert formes_[0]["layout"]["rotation"] == 15 and abs(formes_[0]["layout"]["width"] - 1800000 / 12192000) < 1e-3
    assert formes_[-1]["style"]["fill"] == ACCENT1 and formes_[-1]["name"] == "Thème"
    n = par_nom(els)
    assert n["Ligne"][0]["content"]["shapeType"] == "line"
    texte = n["Zone de texte"][0]
    assert texte["kind"] == "text" and texte["content"]["text"] == "Texte simple" and texte["style"]["color"] != "#FFFFFF"
    tableau = next(e for e in els if e["kind"] == "table")
    # P7-20 : l'en-tête est la 1re ligne (r0) dès l'import, comme après la migration P5 à la création
    assert [[c["value"] for c in r["cells"].values()] for r in tableau["content"]["rows"]] == [["Fonds", "Perf."], ["ZZ Actions", 4.2]]
    graphe = n["Graphe"][0]
    assert graphe["kind"] == "chart" and [p_["y"] for p_ in graphe["content"]["series"][0]["cachedPoints"]] == [10.5, 12.25]
    assert len({e["elementId"] for e in els}) == len(els)                        # identifiants uniques
