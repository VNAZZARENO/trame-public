"""P12-17 : placement libre hors slide — projet, import PPTX, export PPTX natif et PDF masqué. Données synthétiques.

Un PPTX synthétique place des objets de chaque nature en dépassement partiel des quatre côtés, entièrement dehors, plus grands
que la slide et pivotés. Attendus : import sans perte ni recadrage, export PowerPoint aux coordonnées d'origine (négatives
comprises), PDF limité à la slide (pixels comptés après rastérisation par pdftoppm)."""
import copy
import io
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Emu

from trame import conversion, projets
from config import Settings
from trame_api import creer_app

W, H = 12192000, 6858000
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
PREUVES = os.environ.get("P12_17_PREUVES")

# nom : (left, top, width, height, rotation, couleur, nature)
OBJETS = {
    "GEANT":      (-2000000, -1000000, 16000000, 9000000, 0, "FFFF00", "rect"),       # plus grand que la slide, 4 côtés
    "GAUCHE":     (-1000000, 1000000, 3000000, 1500000, 0, "FF00FF", "rect"),         # dépasse à gauche
    "DROITE_BAS": (10500000, 5800000, 3000000, 2000000, 0, "00AA00", "rect"),         # dépasse à droite et en bas
    "DEHORS":     (13000000, 1000000, 1000000, 1000000, 0, "00FFFF", "rect"),         # entièrement dehors (droite)
    "DEHORS_NEG": (-3000000, -2500000, 1000000, 1000000, 0, "00FFFF", "rect"),        # entièrement dehors (coordonnées négatives)
    "PIVOTE_HAUT": (4000000, -800000, 2000000, 1200000, 30, "0000FF", "rect"),        # pivoté, dépasse en haut
    "TEXTE":      (-500000, 4000000, 3000000, 600000, 0, None, "text"),
    "IMAGE":      (-300000, 6000000, 1500000, 1500000, 0, None, "image"),             # bas-gauche
    "TABLEAU":    (11000000, -300000, 2000000, 800000, 0, None, "table"),             # haut-droite
    "GRAPHE":     (-1500000, 2800000, 3000000, 2000000, 0, None, "chart"),            # gauche
}


def source(chemin: Path):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(W), Emu(H)
    s = prs.slides.add_slide(prs.slide_layouts[6])
    for nom, (x, y, l, h, rot, couleur, nature) in OBJETS.items():
        if nature == "rect":
            f = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(x), Emu(y), Emu(l), Emu(h))
            f.fill.solid(); f.fill.fore_color.rgb = RGBColor.from_string(couleur); f.line.fill.background()
        elif nature == "text":
            f = s.shapes.add_textbox(Emu(x), Emu(y), Emu(l), Emu(h)); f.text_frame.text = "Texte hors slide"
        elif nature == "image":
            tampon = io.BytesIO(); Image.new("RGB", (40, 40), (200, 30, 30)).save(tampon, "PNG"); tampon.seek(0)
            f = s.shapes.add_picture(tampon, Emu(x), Emu(y), Emu(l), Emu(h))
        elif nature == "table":
            f = s.shapes.add_table(2, 2, Emu(x), Emu(y), Emu(l), Emu(h))
            for i, c in enumerate(f.table.iter_cells()):
                c.text = f"C{i}"
        else:
            d = CategoryChartData(); d.categories = ["A", "B"]; d.add_series("S", (1.0, 2.0))
            f = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Emu(x), Emu(y), Emu(l), Emu(h), d)
        f.name = nom
        if rot:
            f.rotation = rot
    # groupe partiellement dehors (droite) : deux rectangles
    g = s.shapes.add_group_shape()
    g.name = "GROUPE"
    for i, dx in enumerate((0, 900000)):
        r = g.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(11600000 + dx), Emu(3000000), Emu(800000), Emu(600000))
        r.name = f"MEMBRE{i}"; r.fill.solid(); r.fill.fore_color.rgb = RGBColor.from_string("FF8800"); r.line.fill.background()
    prs.save(chemin)


@pytest.fixture
def reglages(tmp_path):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True, export_pdf=True)
    (r.data_dir / "images").mkdir(parents=True)
    return r


@pytest.fixture
def importe(reglages, tmp_path):
    src = tmp_path / "hors_slide.pptx"
    source(src)
    modele, _ = conversion.convertir(reglages, src, None, src.name)
    p = projets.lire(reglages, projets.creer(reglages, modele, "P12-17 hors slide")["projectId"])
    return reglages, p


def par_nom(p):
    return {e["name"]: e for e in p["slides"][0]["elements"]}


def attendu(nom):
    x, y, l, h, rot, _, _ = OBJETS[nom]
    return x / W, y / H, l / W, h / H, rot


def test_import_conserve_la_geometrie_hors_slide(importe):
    _, p = importe
    els = par_nom(p)
    manquants = [n for n in OBJETS if n not in els]
    assert not manquants, f"objets supprimés à l'import : {manquants}"
    for nom in OBJETS:
        x, y, l, h, rot = attendu(nom)
        lay = els[nom]["layout"]
        assert lay["x"] == pytest.approx(x, abs=2e-6), nom
        assert lay["y"] == pytest.approx(y, abs=2e-6), nom
        assert lay["width"] == pytest.approx(l, abs=2e-6), nom
        if nom != "TABLEAU":   # la hauteur d'un tableau importé suit ses lignes (règle existante, indépendante du placement)
            assert lay["height"] == pytest.approx(h, abs=2e-6), nom
        assert lay["rotation"] == pytest.approx(rot, abs=0.01), nom
    membres = [e for e in p["slides"][0]["elements"] if e["name"].startswith("MEMBRE")]
    assert len(membres) == 2 and membres[1]["layout"]["x"] + membres[1]["layout"]["width"] > 1


def test_projet_accepte_hors_slide_et_refuse_valeurs_aberrantes(importe):
    _, p = importe
    assert projets.erreurs(p) == []
    for champ, mauvais in (("x", float("nan")), ("y", float("inf")), ("x", 1e9), ("width", 0), ("height", -1), ("width", 1e9)):
        q = copy.deepcopy(p)
        q["slides"][0]["elements"][0]["layout"][champ] = mauvais
        assert projets.erreurs(q), (champ, mauvais)   # protection : valeurs non finies, nulles ou aberrantes refusées


def offsets(contenu: bytes):
    z = zipfile.ZipFile(io.BytesIO(contenu))
    slide = etree.fromstring(z.read("ppt/slides/slide1.xml"))
    out = {}
    for nv in slide.iter("{%s}cNvPr" % NS["p"]):
        nom = nv.get("name")
        forme = nv.getparent().getparent()
        xfrm = forme.find(".//a:xfrm", NS)
        if xfrm is None:
            xfrm = forme.find(".//p:xfrm", NS)
        if xfrm is None:
            continue
        off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
        out[nom] = (int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy")), int(xfrm.get("rot", "0")) / 60000)
    return out, z


def test_export_pptx_natif_coordonnees_completes(importe):
    r, p = importe
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                        json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    pos, z = offsets(rep.content)
    if PREUVES:
        Path(PREUVES).mkdir(parents=True, exist_ok=True)
        Path(PREUVES, "export_hors_slide.pptx").write_bytes(rep.content)
        Path(PREUVES, "slide1_export.xml").write_bytes(z.read("ppt/slides/slide1.xml"))
    for nom in ("GEANT", "GAUCHE", "DROITE_BAS", "DEHORS", "DEHORS_NEG", "PIVOTE_HAUT", "TEXTE", "IMAGE", "TABLEAU", "GRAPHE"):
        assert nom in pos, f"{nom} absent de l'export"
        x, y, l, h, rot, _, _ = OBJETS[nom]
        ox, oy, cx, cy, r_ = pos[nom]
        tol = 40   # arrondi des fractions à 6 décimales (≈ 12 EMU) + conversions pt
        if nom == "TABLEAU":   # la hauteur d'un tableau suit ses lignes : position et largeur seulement
            assert abs(ox - x) < tol and abs(oy - y) < tol and abs(cx - l) < tol, (nom, pos[nom])
            continue
        assert abs(ox - x) < tol and abs(oy - y) < tol, (nom, pos[nom], (x, y))
        assert abs(cx - l) < tol and abs(cy - h) < tol, (nom, pos[nom], (l, h))
        assert r_ == pytest.approx(rot, abs=0.01), nom
    assert pos["DEHORS_NEG"][0] < 0 and pos["DEHORS_NEG"][1] < 0
    assert pos["GEANT"][2] > W and pos["GEANT"][3] > H


def pixels(png: Path):
    im = Image.open(png).convert("RGB")
    compte = {}
    for c in im.getdata():
        compte[c] = compte.get(c, 0) + 1
    return im.size, compte


def proche(compte, rgb, tol=40):
    return sum(n for c, n in compte.items() if all(abs(c[i] - rgb[i]) <= tol for i in range(3)))


@pytest.mark.skipif(not shutil.which("pdftoppm") and not os.environ.get("PDFTOPPM"), reason="pdftoppm indisponible")
def test_pdf_masque_strictement_hors_slide(importe, tmp_path):
    from trame import export_pdf
    r, p = importe
    res = export_pdf.generer(r, p, False)
    assert res.octets, res.avertissements
    pdf = tmp_path / "hors_slide.pdf"
    pdf.write_bytes(res.octets)
    outil = os.environ.get("PDFTOPPM") or shutil.which("pdftoppm")
    subprocess.run([outil, "-r", "40", "-png", "-singlefile", str(pdf), str(tmp_path / "page")], check=True)
    taille, compte = pixels(tmp_path / "page.png")
    assert abs(taille[0] / taille[1] - 16 / 9) < 0.02, taille        # page = slide 16:9, jamais agrandie par le débordement
    assert proche(compte, (255, 255, 0)) > 0                         # GEANT : partie visible conservée
    assert proche(compte, (255, 0, 255)) > 0                         # GAUCHE : partie visible conservée
    assert proche(compte, (0, 0, 255)) > 0                           # PIVOTE_HAUT : partie visible conservée
    assert proche(compte, (0, 255, 255), 30) == 0                    # DEHORS / DEHORS_NEG : invisibles
    if PREUVES:
        Path(PREUVES).mkdir(parents=True, exist_ok=True)
        shutil.copy(pdf, Path(PREUVES, "export_hors_slide.pdf"))
        shutil.copy(tmp_path / "page.png", Path(PREUVES, "pdf_page1.png"))
