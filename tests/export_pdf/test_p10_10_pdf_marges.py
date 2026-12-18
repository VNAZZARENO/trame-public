"""P10-10 — PDF réel : la disposition intérieure suit les marges (moteur Workspace) ; cadre extérieur identique ; marges excessives : colonnes
toujours dessinées. Données synthétiques."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from PIL import Image

from test_export_pdf import pdf
from conftest import fixture_projet, poppler


def rendre(client, enregistrer, tmp_path, nom, marges, petit=False):
    projet = fixture_projet()
    g = next(e for s in projet["slides"] for e in s["elements"] if e["elementId"] == "el-combo")
    g["layout"].update(x=0.02, y=0.02, width=(120 / 960 if petit else 0.45), height=(100 / 540 if petit else 0.4))
    g["style"].update(showTitle=False, title=None)
    g["style"].pop("layout", None)
    g["style"].pop("description", None)
    if marges:
        g["style"]["chartMargins"] = marges
    rep = pdf(client, enregistrer(projet))
    assert rep.status_code == 200
    f = tmp_path / f"{nom}.pdf"
    f.write_bytes(rep.content)
    sortie = Path(os.environ.get("TRAME_P6_AUDIT_DIR", str(tmp_path))) / "pdf"
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / f"p10_10_{nom}.pdf").write_bytes(rep.content)
    subprocess.run([poppler("pdftoppm"), "-png", "-r", "100", "-f", "3", "-l", "3", str(f), str(sortie / f"p10_10_{nom}")], check=True)
    png = next(p for p in sortie.iterdir() if p.name.startswith(f"p10_10_{nom}-") and p.suffix == ".png")
    return Image.open(png).convert("RGB"), g


def colonnes(im, g, petit=False):
    """Boîte englobante des pixels de la couleur de la série 1 (colonnes) dans le cadre du graphique."""
    W, H = im.size
    w, h = (120 / 960, 100 / 540) if petit else (0.45, 0.4)
    c = g["style"]["seriesStyles"]["s1"]["color"].lstrip("#")
    ref = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    zone = im.crop((0, 0, int(W * (w + 0.06)), int(H * (h + 0.06))))
    pts = [(i % zone.width, i // zone.width) for i, p in enumerate(zone.getdata()) if sum(abs(a - b) for a, b in zip(p, ref)) < 60]
    assert len(pts) > 100
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def test_pdf_marges_disposition_et_cadre(client, enregistrer, tmp_path):
    im0, g = rendre(client, enregistrer, tmp_path, "auto", None)
    b0 = colonnes(im0, g)
    im1, _ = rendre(client, enregistrer, tmp_path, "larges", {"mode": "large", "top": 28, "right": 28, "bottom": 28, "left": 28})
    b1 = colonnes(im1, g)
    im2, _ = rendre(client, enregistrer, tmp_path, "asym", {"mode": "custom", "top": 5, "right": 5, "bottom": 5, "left": 55})
    b2 = colonnes(im2, g)
    assert b1[0] > b0[0] and b1[1] > b0[1] and b1[2] < b0[2] and b1[3] < b0[3], (b0, b1)   # larges : contenu rétréci de tous les côtés
    assert b2[0] - b0[0] > b1[0] - b0[0]                                                    # marge gauche 55 pt : décalage gauche plus grand que 28 pt
    assert im0.size == im1.size == im2.size                                                 # page identique


def test_pdf_marges_excessives_donnees_dessinees(client, enregistrer, tmp_path):
    im, g = rendre(client, enregistrer, tmp_path, "excessives", {"mode": "custom", "top": 60, "right": 60, "bottom": 60, "left": 60}, petit=True)
    b = colonnes(im, g, petit=True)
    assert b[2] > b[0] and b[3] > b[1]
