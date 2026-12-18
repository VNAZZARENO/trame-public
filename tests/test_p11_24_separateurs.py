"""Mécanismes OOXML synthétiques des séparateurs."""
import io

import pytest
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt

from test_p8_10_d4_import_2pt import exporter, importer, reglages
from trame.conversion import Convertisseur, Theme


def add(parent, tag, **attrs):
    node = OxmlElement(tag)
    for key, value in attrs.items():
        node.set(key, str(value))
    parent.append(node)
    return node


@pytest.mark.parametrize("fill,stroke,render", [
    ("gradient-preset", False, True),
    ("gradient-preset", False, False),
    ("gradient-rgb", True, True),
    ("pattern", True, True),
])
def test_forme_libre_remplissage_non_pris_en_charge(tmp_path, monkeypatch, fill, stroke, render):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    builder = slide.shapes.build_freeform(0, 0)
    builder.add_line_segments([(1270000, 0), (500000, 900000)], close=True)
    shape = builder.convert_to_shape(origin_x=127000, origin_y=250000)
    if fill == "pattern":
        add(shape._element.spPr, "a:pattFill", prst="pct50")
    else:
        shape.fill.gradient()
        stops = shape._element.xpath("./p:spPr/a:gradFill/a:gsLst/a:gs")
        for stop in stops:
            for node in list(stop):
                stop.remove(node)
            if fill == "gradient-preset":
                add(stop, "a:prstClr", val="red")
            else:
                add(stop, "a:srgbClr", val="246381")
    if stroke:
        shape.line.color.rgb = RGBColor.from_string("102030")
    else:
        shape.line.fill.background()
    source = tmp_path / "libre.pptx"
    prs.save(source)
    conv = Convertisseur(reglages(tmp_path), source, None)
    slide = conv.pres.slides[0]
    shape, = slide.shapes
    if render:
        conv._rendu = Image.new("RGB", (720, 540), "#781234")
    calls = []
    decoupe = conv._decoupe

    def trace(*args):
        calls.append(args[2])
        return decoupe(*args)

    monkeypatch.setattr(conv, "_decoupe", trace)
    box = conv.cadre.boite(shape, ((0, 0), (1, 1)))
    result = conv._forme(shape, box, Theme(slide.slide_layout.slide_master), slide.slide_layout.slide_master)
    assert len(calls) == 1, (calls, [e["kind"] for e in result])
    element, = result
    assert element["kind"] == "image"
    assert bool(element["content"]["src"]) is render
    assert (conv.en_image, conv.perdus) == ((1, 0) if render else (0, 1))


def test_forme_libre_native_apres_aller_retour(tmp_path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    builder = slide.shapes.build_freeform(0, 0)
    builder.add_line_segments([(1270000, 5000), (500000, 900000)], close=True)
    shape = builder.convert_to_shape(origin_x=-12700, origin_y=250000)
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor.from_string("246381")
    shape.line.fill.background()
    shape.rotation = 17
    src = tmp_path / "libre.pptx"
    prs.save(src)
    settings = reglages(tmp_path)
    model = importer(settings, src)
    element, = model["slides"][0]["elements"]
    assert element["kind"] == "shape" and element["content"]["shapeType"] == "freeform"
    assert element["layout"]["x"] == pytest.approx(-12700 / prs.slide_width, abs=1e-6)
    assert element["layout"]["rotation"] == 17
    out = exporter(settings, model)
    native, = Presentation(io.BytesIO(out)).slides[0].shapes
    assert native._element.xpath("./p:spPr/a:custGeom/a:pathLst/a:path/a:lnTo")
    assert native.left == pytest.approx(shape.left, abs=10)
    assert native.rotation == 17
    src.write_bytes(out)
    assert importer(settings, src)["slides"][0]["elements"][0]["content"] == element["content"]


@pytest.mark.parametrize("show_layout", [True, False])
def test_disposition_rotation_puces_police_et_marges(tmp_path, show_layout):
    prs = Presentation()
    layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(layout)
    line = layout.shapes._spTree
    connector = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Pt(150), Pt(80), Pt(450), Pt(80))
    connector.rotation = 90
    connector._element.spPr.xfrm.set("flipV", "1")
    line.append(connector._element)
    if not show_layout:
        slide._element.set("showMasterSp", "0")
    box = slide.placeholders[1]
    parent = layout.placeholders.get(idx=box.placeholder_format.idx)
    style = parent._element.xpath("./p:txBody/a:lstStyle")[0]
    level = add(style, "a:lvl1pPr", marL=228600, indent=-114300)
    add(add(level, "a:buClr"), "a:srgbClr", val="C57100")
    add(level, "a:buFont", typeface="Arial")
    add(level, "a:buChar", char="▪")
    box.text = "Premier"
    other = box.text_frame.add_paragraph()
    other.text = "Sans marqueur"
    add(other._p.get_or_add_pPr(), "a:buNone")
    zone = slide.shapes.add_textbox(Pt(10), Pt(-70), Pt(320), Pt(570))
    zone.text_frame.text = "7"
    zone.text_frame.margin_left = Pt(11)
    zone.text_frame.paragraphs[0].runs[0].font.name = "Arial"
    zone.text_frame.paragraphs[0].runs[0].font.size = Pt(700)
    src = tmp_path / "separateur.pptx"
    prs.save(src)
    settings = reglages(tmp_path)
    model = importer(settings, src)
    elements = model["slides"][0]["elements"]
    lines = [e for e in elements if e["content"].get("shapeType") == "line"]
    if show_layout:
        inherited, = lines
        assert inherited["decor"] and inherited["locked"]
        assert inherited["layout"]["rotation"] == 90
    else:
        assert lines == []
    texts = {e["content"]["text"]: e for e in elements if e["kind"] == "text"}
    p, q = texts["Premier\nSans marqueur"]["content"]["paragraphs"]
    assert p["list"] == {"type": "bullet", "char": "▪", "font": "Arial", "color": "#C57100"}
    assert p["indent"] == {"leftPt": 18, "firstLinePt": -9}
    assert q["list"] is None
    assert texts["7"]["style"]["fontSizePt"] == 700
    assert texts["7"]["style"]["fontFamily"] == "Arial"
    assert texts["7"]["style"]["textMarginsPt"]["left"] == 11
    native = Presentation(io.BytesIO(exporter(settings, model))).slides[0]
    assert native._element.xpath(".//a:buClr/a:srgbClr[@val='C57100']")
    assert native._element.xpath(".//a:bodyPr[@lIns='139700']")
    assert native._element.xpath(".//a:rPr[@sz='70000']/a:latin[@typeface='Arial']")
