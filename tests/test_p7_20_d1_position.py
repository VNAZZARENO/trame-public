"""P7-20 — D1 après contre-audit : un tableau importé agrandi par son texte (comme dans PowerPoint) garde sa POSITION
d'origine ; il n'est jamais remonté silencieusement, aucun objet voisin ne bouge, et un dépassement du bas de la
diapositive est signalé. Source synthétique : tableau près du bas, hauteur d'origine insuffisante, texte sur plusieurs
lignes, marges personnalisées, trois objets voisins. Le PPTX source n'est jamais modifié."""
import hashlib
import io

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.util import Pt

from config import Settings
from trame import conversion, projets
from trame_api import creer_app

TABLEAU = (200, 470, 240, 36)                     # x, y, largeur, hauteur (pt) : 2 lignes de 18 pt, trop basses
VOISINS = {"Voisin gauche": (20, 470, 150, 40), "Voisin dessus": (200, 400, 240, 40), "Voisin droite": (460, 480, 100, 30)}


def source_bas_de_slide(path):
    prs = Presentation()                                              # 4:3, 720 × 540 pt
    s = prs.slides.add_slide(prs.slide_layouts[6])
    for nom, (x, y, w, h) in VOISINS.items():   # zones de texte : importées et réexportées comme objets TRAME
        forme = s.shapes.add_textbox(Pt(x), Pt(y), Pt(w), Pt(h))
        forme.name, forme.text_frame.text = nom, nom
    x, y, w, h = TABLEAU
    gf = s.shapes.add_table(2, 3, Pt(x), Pt(y), Pt(w), Pt(h))
    gf.name = "Tableau bas"
    t = gf.table
    for i in range(2):
        t.rows[i].height = Pt(18)
        for j in range(3):
            c = t.cell(i, j)
            c.text = f"Titre {j + 1}" if i == 0 else "Commentaire de gestion assez long pour revenir plusieurs fois à la ligne"
            for run in c.text_frame.paragraphs[0].runs:
                run.font.size = Pt(11)
            tc = c._tc.get_or_add_tcPr()
            for a, v in (("marL", 45720), ("marR", 45720), ("marT", 91440), ("marB", 91440)):   # 3,6 / 7,2 pt
                tc.set(a, str(v))
    prs.save(path)


def importer(tmp_path):
    src = tmp_path / "bas_de_slide.pptx"
    source_bas_de_slide(src)
    empreinte = hashlib.sha256(src.read_bytes()).hexdigest()
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True)
    modele, _ = conversion.convertir(r, src, None, src.name)
    p = projets.lire(r, projets.creer(r, modele, "Position bas de slide")["projectId"])
    assert hashlib.sha256(src.read_bytes()).hexdigest() == empreinte
    return r, p


def elements(p):
    return {e.get("name"): e for e in p["slides"][0]["elements"]}


def pt(layout, taille=(720, 540)):
    return tuple(round(v, 2) for v in (layout["x"] * taille[0], layout["y"] * taille[1], layout["width"] * taille[0], layout["height"] * taille[1]))


def test_position_conservee_voisins_immobiles_depassement_signale(tmp_path):
    r, p = importer(tmp_path)
    el = elements(p)
    x, y, w, h = pt(el["Tableau bas"]["layout"])
    assert (x, y, w) == pytest.approx(TABLEAU[:3], abs=0.05)                       # position d'origine conservée
    assert h > TABLEAU[3] and y + h > 540                                         # agrandi vers le bas, comme PowerPoint
    assert "dépasse le bas de la diapositive" in el["Tableau bas"]["description"]   # signalé, jamais silencieux
    for nom, attendu in VOISINS.items():
        assert pt(el[nom]["layout"]) == pytest.approx(attendu, abs=0.05), nom        # voisins immobiles
    assert projets.erreurs(p) == []
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                        json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    formes = {s.name: s for s in Presentation(io.BytesIO(rep.content)).slides[0].shapes}
    tab = next(s for s in formes.values() if s.has_table)
    assert (round(tab.left / 12700, 2), round(tab.top / 12700, 2)) == pytest.approx(TABLEAU[:2], abs=0.05)   # réexport
    for nom, (vx, vy, vw, vh) in VOISINS.items():
        f = next(s for s in formes.values() if s.name == nom)
        assert (round(f.left / 12700, 2), round(f.top / 12700, 2)) == pytest.approx((vx, vy), abs=0.05), nom
