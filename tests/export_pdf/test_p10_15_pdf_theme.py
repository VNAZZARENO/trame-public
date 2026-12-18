"""P10-15 — compatibilité PDF : un graphique synthétique portant les propriétés SÉRIALISÉES d'un thème graphique (application simulée par le test, P10-21 non
développé) s'exporte en PDF vectoriel ; fond, zone de tracé et palette réellement dessinés ; données inchangées. Données synthétiques."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from PIL import Image

from test_export_pdf import pdf
from conftest import fixture_projet, poppler

STYLE = {"palette": ["#CC0000", "#00AA00", "#0000CC"], "background": "#FFF3CD", "plotArea": {"background": "#E6F4EA", "opacity": 1},
         "titleStyle": {"color": "#AA3300", "fontSizePt": 18}, "legendStyle": {"color": "#445566"}, "showGridlines": False}


def donnees(g):
    return json.dumps([g["content"], g["bindings"]], sort_keys=True)


def test_pdf_graphique_avec_style_de_theme(client, enregistrer, tmp_path):
    projet = fixture_projet()
    g = next(e for s in projet["slides"] for e in s["elements"] if e["elementId"] == "el-combo")
    avant = donnees(g)
    g["layout"].update(x=0.02, y=0.02, width=0.45, height=0.4)
    for i, s in enumerate(g["content"]["series"]):
        g["style"]["seriesStyles"][s["seriesKey"]]["color"] = STYLE["palette"][i % 3]
    for k in ("background", "plotArea", "titleStyle", "legendStyle", "showGridlines"):
        g["style"][k] = STYLE[k]
    g["style"].update(showTitle=True, title="Titre du thème")
    g["style"].pop("layout", None)
    rep = pdf(client, enregistrer(projet))
    assert rep.status_code == 200 and rep.content.startswith(b"%PDF-")
    f = tmp_path / "theme.pdf"
    f.write_bytes(rep.content)
    sortie = Path(os.environ.get("TRAME_P6_AUDIT_DIR", str(tmp_path))) / "pdf"
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / "p10_15_graphique_style_theme.pdf").write_bytes(rep.content)
    subprocess.run([poppler("pdftoppm"), "-png", "-r", "100", "-f", "3", "-l", "3", str(f), str(sortie / "p10_15_graphique_style_theme")], check=True)
    png = next(p for p in sortie.iterdir() if p.name.startswith("p10_15_graphique_style_theme-") and p.suffix == ".png")
    im = Image.open(png).convert("RGB")
    W, H = im.size
    px = list(im.crop((0, 0, int(W * 0.5), int(H * 0.45))).getdata())
    assert sum(1 for r, gg, b in px if r > 180 and gg < 60 and b < 60) > 150                      # colonnes de la palette du thème
    assert sum(1 for r, gg, b in px if abs(r - 0xE6) < 6 and abs(gg - 0xF4) < 6 and abs(b - 0xEA) < 6) > 500   # fond de la zone de tracé
    assert donnees(g) == avant                                                                    # données intactes


def _rendu_pdf(client, enregistrer, tmp_path, nom, style):
    projet = fixture_projet()
    g = next(e for s in projet["slides"] for e in s["elements"] if e["elementId"] == "el-combo")
    g["layout"].update(x=0.02, y=0.02, width=0.45, height=0.4)
    g["style"].pop("layout", None)
    g["style"].update(showTitle=True, title="Intégration", showGridlines=True)
    for k, couleur in zip(g["style"]["seriesStyles"], ("#888888", "#BBBBBB", "#999999")):
        g["style"]["seriesStyles"][k]["color"] = couleur
    for k, v in style.items():
        g["style"][k] = v
    avant = donnees(g)
    rep = pdf(client, enregistrer(projet))
    assert rep.status_code == 200 and rep.content.startswith(b"%PDF-")
    f = tmp_path / (nom + ".pdf")
    f.write_bytes(rep.content)
    sortie = Path(os.environ.get("TRAME_P6_AUDIT_DIR", str(tmp_path))) / "pdf"
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / (nom + ".pdf")).write_bytes(rep.content)
    subprocess.run([poppler("pdftoppm"), "-png", "-r", "100", "-f", "3", "-l", "3", str(f), str(sortie / nom)], check=True)
    png = next(p for p in sortie.iterdir() if p.name.startswith(nom + "-") and p.suffix == ".png")
    im = Image.open(png).convert("RGB")
    W, H = im.size
    assert donnees(g) == avant                                                                    # données utilisées inchangées
    return list(im.crop((0, 0, int(W * 0.5), int(H * 0.45))).getdata())


def _compte(px, cible, tol=40):
    return sum(1 for r, g, b in px if abs(r - cible[0]) < tol and abs(g - cible[1]) < tol and abs(b - cible[2]) < tol)


def test_pdf_axes_quadrillage_colonnes_marqueurs(client, enregistrer, tmp_path):
    """Batch 10 : polices / couleurs des axes, quadrillage, espacement des colonnes et marqueurs réellement dessinés dans le PDF vectoriel."""
    base = _rendu_pdf(client, enregistrer, tmp_path, "b10_pdf_base", {"gapWidthPct": 0})
    style = {"gapWidthPct": 300, "axisX": {"show": True, "title": None, "labelStyle": {"color": "#AA0000", "fontSizePt": 14, "bold": True}},
             "axisY": {"show": True, "title": None, "labelStyle": {"color": "#0000CC", "fontSizePt": 10}},
             "gridlines": {"value": {"color": "#00AA00", "widthPt": 2, "dash": "solid"}, "category": {"show": True, "color": "#AA00AA", "widthPt": 1.5}}}
    px = _rendu_pdf(client, enregistrer, tmp_path, "b10_pdf_styles", style)
    assert _compte(px, (0xAA, 0, 0)) > 80 and _compte(base, (0xAA, 0, 0)) == 0                    # libellés de l'axe X
    assert _compte(px, (0, 0, 0xCC)) > 40 and _compte(base, (0, 0, 0xCC)) == 0                    # libellés de l'axe Y
    assert _compte(px, (0, 0xAA, 0)) > 200 and _compte(base, (0, 0xAA, 0)) == 0                   # quadrillage des valeurs
    assert _compte(px, (0xAA, 0, 0xAA)) > 100 and _compte(base, (0xAA, 0, 0xAA)) == 0             # quadrillage des catégories
    assert _compte(base, (0x88, 0x88, 0x88), 12) > 1.5 * _compte(px, (0x88, 0x88, 0x88), 12) > 0  # colonnes plus étroites avec 300 % d'espacement
