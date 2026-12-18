"""P10-08 correctifs finaux — PDF réel (moteur Workspace) : D1 OFF général (série « Afficher » comprise) = aucune étiquette ; D3 reproduction
EXACTE du petit graphique 120 x 100 à étiquettes 28 pt du précédent ZIP = étiquettes masquées temporairement, colonnes dessinées, puis
restauration (graphique agrandi) ; nuage de points avec étiquettes. Données synthétiques."""
from __future__ import annotations

import subprocess

from test_p10_08_pdf_etiquettes import projet_etiquettes, rendre
from conftest import poppler


def test_pdf_d1_off_general_aucune_etiquette(client, enregistrer, tmp_path):
    projet, combo, cam = projet_etiquettes(True)
    combo["style"]["dataLabels"]["hideAll"] = True
    combo["style"]["seriesStyles"].setdefault("s1", {})["dataLabels"] = {"show": True}               # série explicitement « Afficher »
    cam["style"]["dataLabels"]["hideAll"] = True
    _f, texte, _s = rendre(client, enregistrer, tmp_path, "d1_off_general", projet)
    assert "12,50 %" not in texte and "3,25 %" not in texte and "41,50 €" not in texte


def test_pdf_d3_reproduction_exacte_masquee_puis_restauree(client, enregistrer, tmp_path):
    from PIL import Image
    projet, combo, _cam = projet_etiquettes(True, petit=True)                                       # même projet que p10_08_petit_28pt.pdf (V90)
    avant = repr(combo)
    f, texte, sortie = rendre(client, enregistrer, tmp_path, "d3_petit_28pt_protege", projet)
    subprocess.run([poppler("pdftoppm"), "-png", "-r", "120", "-f", "3", "-l", "3", str(f), str(sortie / "p10_08_d3_petit_28pt_protege")], check=True)
    assert "12,50 %" not in texte and "15,00" not in texte                                          # étiquettes masquées temporairement
    png = next(p for p in sortie.iterdir() if p.name.startswith("p10_08_d3_petit_28pt_protege") and p.suffix == ".png")
    im = Image.open(png).convert("RGB")
    W, H = im.size
    zone = im.crop((0, 0, int(W * (120 / 960 + 0.06)), int(H * (100 / 540 + 0.06))))
    c = combo["style"]["seriesStyles"]["s1"]["color"].lstrip("#")
    r0, g0, b0 = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    assert sum(1 for r, g, b in zone.getdata() if abs(r - r0) + abs(g - g0) + abs(b - b0) < 60) > 150   # colonnes dessinées
    assert sum(1 for r, g, b in zone.getdata() if r > 150 and g < 90 and b < 40) < 20                  # plus de texte #AA3300 débordant
    assert repr(combo) == avant and combo["style"]["dataLabels"]["fontSizePt"] == 28                  # modèle intact
    # restauration : même graphique agrandi, mêmes étiquettes (taille 12) -> dessinées
    projet, combo, _cam = projet_etiquettes(True, petit=True)
    combo["layout"].update(width=0.45, height=0.42)
    combo["style"]["dataLabels"]["fontSizePt"] = 12
    _f, texte, _s = rendre(client, enregistrer, tmp_path, "d3_agrandi_restaure", projet)
    assert "12,50 %" in texte and "3,25 %" in texte


def test_pdf_nuage_de_points(client, enregistrer, tmp_path):
    projet, _combo, _cam = projet_etiquettes(False)
    nuage = next(e for s in projet["slides"] for e in s["elements"] if e["elementId"] == "el-nuage")
    nuage["style"]["dataLabels"] = {"show": True, "position": "below", "content": "value", "format": {"kind": "number", "decimals": 2, "currency": None},
                                    "fontSizePt": 10, "color": "#445566", "lastPointOnly": False}
    ys = [p["y"] for p in nuage["content"]["series"][0]["cachedPoints"]]
    _f, texte, _s = rendre(client, enregistrer, tmp_path, "nuage", projet)
    attendus = [f"{y:.2f}".replace(".", ",") for y in ys]
    assert all(a in texte for a in attendus), (attendus, texte[:1500])
