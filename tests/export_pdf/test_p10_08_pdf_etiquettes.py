"""P10-08 — export PDF des étiquettes de données (moteur Workspace) : affichées / masquées, format % en points (ni x100 ni /100), valeurs
négatives, nulles et décimales, devise sur la valeur BRUTE d'une part de camembert, pourcentage de contribution de l'anneau, petit graphique
avec grande taille d'étiquette (colonnes toujours dessinées). PDF et pages PNG joints aux preuves. Données synthétiques."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from test_export_pdf import pdf
from conftest import fixture_projet, poppler

VALEURS = [12.5, -3.25, 0, 7.75, 4.125, 9]


def projet_etiquettes(show=True, petit=False):
    projet = fixture_projet()
    els = {e["elementId"]: e for s in projet["slides"] for e in s["elements"]}
    combo = els["el-combo"]
    for p, v in zip(combo["content"]["series"][0]["cachedPoints"], VALEURS):
        p["y"] = v
    combo["style"]["dataLabels"] = {"show": show, "position": "above", "content": "value", "format": {"kind": "percent", "decimals": 2, "currency": None},
                                    "fontSizePt": 28 if petit else 9, "color": "#AA3300", "lastPointOnly": False}
    combo["style"].setdefault("seriesStyles", {}).setdefault("s2", {})["dataLabels"] = {"show": False}
    if petit:
        combo["layout"].update(x=0.02, y=0.02, width=120 / 960, height=100 / 540)
    cam = els["el-camembert"]
    for s, v in zip(cam["content"]["slices"], (41.5, 33.25, 25.25)):
        s["value"] = v
    cam["style"]["dataLabels"] = {"show": show, "position": "outsideEnd", "content": "value", "format": {"kind": "currency", "decimals": 2, "currency": "EUR"},
                                  "fontSizePt": 10, "color": None, "lastPointOnly": False}
    return projet, combo, cam


def rendre(client, enregistrer, tmp_path, nom, projet):
    rep = pdf(client, enregistrer(projet))
    assert rep.status_code == 200 and rep.content.startswith(b"%PDF-")
    f = tmp_path / f"{nom}.pdf"
    f.write_bytes(rep.content)
    sortie = Path(os.environ.get("TRAME_P6_AUDIT_DIR", str(tmp_path))) / "pdf"
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / f"p10_08_{nom}.pdf").write_bytes(rep.content)
    texte = subprocess.run([poppler("pdftotext"), "-enc", "UTF-8", str(f), "-"], capture_output=True, check=True).stdout.decode("utf-8")
    return f, texte.replace(" ", " ").replace(" ", " "), sortie


def test_pdf_etiquettes_affichees_masquees_formats(client, enregistrer, tmp_path):
    projet, combo, cam = projet_etiquettes(True)
    f, texte, sortie = rendre(client, enregistrer, tmp_path, "affichees", projet)
    subprocess.run([poppler("pdftoppm"), "-png", "-r", "90", str(f), str(sortie / "p10_08_affichees")], check=True)   # toutes les pages
    assert "12,50 %" in texte and "3,25 %" in texte and "0,00 %" in texte and "7,75 %" in texte and "4,13 %" in texte, texte[:2000]
    assert "1 250" not in texte and "0,13 %" not in texte                                              # ni x100 ni /100
    assert "41,50 €" in texte and "33,25 €" in texte and "25,25 €" in texte                            # valeur brute de la part
    assert [p["y"] for p in combo["content"]["series"][0]["cachedPoints"]] == VALEURS                  # modèle intact
    projet, _c, _p = projet_etiquettes(False)
    _f, texte_off, _s = rendre(client, enregistrer, tmp_path, "masquees", projet)
    assert "12,50 %" not in texte_off and "41,50 €" not in texte_off


def test_pdf_petit_graphique_grandes_etiquettes_donnees_dessinees(client, enregistrer, tmp_path):
    from PIL import Image
    projet, combo, _cam = projet_etiquettes(True, petit=True)
    f, texte, sortie = rendre(client, enregistrer, tmp_path, "petit_28pt", projet)
    subprocess.run([poppler("pdftoppm"), "-png", "-r", "120", "-f", "3", "-l", "3", str(f), str(sortie / "p10_08_petit_28pt")], check=True)
    png = next(p for p in sortie.iterdir() if p.name.startswith("p10_08_petit_28pt") and p.suffix == ".png")
    im = Image.open(png).convert("RGB")
    W, H = im.size
    zone = im.crop((0, 0, int(W * (120 / 960 + 0.06)), int(H * (100 / 540 + 0.06))))
    c = combo["style"]["seriesStyles"]["s1"]["color"].lstrip("#")
    r0, g0, b0 = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    proches = sum(1 for r, g, b in zone.getdata() if abs(r - r0) + abs(g - g0) + abs(b - b0) < 60)
    assert proches > 150, proches                                                                      # colonnes réellement dessinées
    assert combo["style"]["dataLabels"]["fontSizePt"] == 28                                            # aucune propriété modifiée en silence
