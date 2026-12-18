"""P11-38 : exports RÉELS (PDF par Edge sans interface + PPTX natif) d'une courbe temporelle synthétique, et mesure numérique du tracé dans le PDF.

Usage : python p11_38_exports_reels.py <dossier de sortie> <étiquette>   (étiquette = avant | apres)
Écrit <dossier>/<étiquette>_courbe.pdf / .pptx / _pdf.png et affiche en JSON : abscisses (pixels) du premier / dernier pixel de la courbe,
du début / fin des lignes de quadrillage (= bords gauche et droit de la zone de tracé), et leur écart. Données synthétiques uniquement.
Prend le verrou navigateur commun (Edge sans interface = campagne navigateur).
"""
import dataclasses
import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))
from p11_38_banc import verrou_navigateur
from p11_38_cas import MENSUELLES
from test_p10_11_d3_d5_export import graphe
from trame import projets
from trame_api import creer_app

import tempfile


def mesurer_png(chemin, etiquette):
    """Quadrillage = plus longue plage CONTIGUE de pixels gris sur la rangée la plus grise (bords de la zone de tracé) ; courbe = pixels bleus
    entre ces bords (la pastille de légende, hors zone de tracé, est exclue)."""
    from collections import Counter
    from PIL import Image
    im = Image.open(chemin).convert("RGB")
    w, h = im.size
    px = im.load()
    est_gris = lambda c: 215 <= c[0] <= 240 and abs(c[0] - c[1]) < 6 and abs(c[1] - c[2]) < 12
    meilleur = (0, 0, 0)   # (longueur, début, fin) de la plus longue plage grise contiguë, toutes rangées
    for y in range(h):
        x = 0
        while x < w:
            if est_gris(px[x, y]):
                d = x
                while x < w and est_gris(px[x, y]):
                    x += 1
                if x - d > meilleur[0]:
                    meilleur = (x - d, d, x - 1)
            else:
                x += 1
    _, g, d = meilleur
    bx = [x for y in range(h) for x in range(max(0, g - 3), min(w, d + 4)) if px[x, y][2] > 150 and px[x, y][0] < 90 and px[x, y][2] - px[x, y][0] > 100]
    bl, br = min(bx), max(bx)
    return {"etiquette": etiquette, "image_px": [w, h], "dpi": 144, "quadrillage_gauche_px": g, "quadrillage_droit_px": d,
            "courbe_gauche_px": bl, "courbe_droit_px": br, "ecart_gauche_px": bl - g, "ecart_droit_px": d - br,
            "ecart_gauche_pt": round((bl - g) * 72 / 144, 2), "ecart_droit_pt": round((d - br) * 72 / 144, 2)}


def main(sortie, etiquette):
    sortie = Path(sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="p1138_"))
    r, m, ch = graphe(tmp, [MENSUELLES], {"timeScale": "time", "labelFormat": "monthYear"}, "line", nom="courbe")
    ch["style"]["seriesStyles"]["s1"]["showMarkers"] = False
    r = dataclasses.replace(r, export_pdf=True, export_pptx=True)
    p = projets.creer(r, m, "P11-38")
    cl = TestClient(creer_app(r))
    corps = {"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]}
    with verrou_navigateur():
        pdf = cl.post(f"/api/projets/{p['projectId']}/export.pdf", json=corps)
    pptx = cl.post(f"/api/projets/{p['projectId']}/export.pptx", json=corps)
    assert pdf.status_code == 200, pdf.text[:300]
    assert pptx.status_code == 200, pptx.text[:300]
    (sortie / f"{etiquette}_courbe.pdf").write_bytes(pdf.content)
    (sortie / f"{etiquette}_courbe.pptx").write_bytes(pptx.content)
    base = sortie / f"{etiquette}_pdf"
    subprocess.run(["pdftoppm", "-png", "-r", "144", "-singlefile", str(sortie / f"{etiquette}_courbe.pdf"), str(base)], check=True)
    from PIL import Image
    res = mesurer_png(str(base) + ".png", etiquette)
    (sortie / f"{etiquette}_mesure_pdf.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res))


if __name__ == "__main__":
    if sys.argv[1] == "--png":   # re-mesure d'un PNG existant : --png <fichier.png> <étiquette>
        print(json.dumps(mesurer_png(sys.argv[2], sys.argv[3])))
    else:
        main(sys.argv[1], sys.argv[2])
