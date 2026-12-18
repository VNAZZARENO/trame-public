"""P7-20 — décision A : une cellule VIDE dans le PowerPoint source reste vide ("") dans TRAME puis dans le PowerPoint
réexporté ; « Non renseigné » reste réservé à une donnée réellement absente (null). Le texte littéral « Non renseigné »
est conservé ; les paragraphes d'une cellule source restent sur des lignes distinctes. Données synthétiques ; le PPTX
source n'est jamais modifié."""
import hashlib
import io

from fastapi.testclient import TestClient
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from pptx.util import Pt

from config import Settings
from trame import conversion, projets
from trame_api import creer_app

H = 21.6   # hauteur de chaque ligne dans la source (pt)


def source_pptx(path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    t = slide.shapes.add_table(6, 4, Pt(20), Pt(20), Pt(288), Pt(6 * H)).table
    for j in range(4):
        t.columns[j].width = Pt(72)                                   # colonnes étroites : « Non renseigné » y tiendrait sur 2 lignes
    for i in range(6):
        t.rows[i].height = Pt(H)
    t.cell(2, 0).merge(t.cell(2, 1))                                  # fusion horizontale à origine vide
    t.cell(3, 3).merge(t.cell(4, 3))                                  # fusion verticale à origine vide
    textes = {(0, 0): "H1", (0, 1): "H2", (0, 2): "H3", (0, 3): "H4",
              (1, 0): "", (1, 1): "Non renseigné", (1, 2): "0", (1, 3): "texte",
              (2, 2): "", (2, 3): " ",
              (3, 0): "a", (3, 1): "", (3, 2): "5",
              (4, 0): "ligne un", (4, 1): "", (4, 2): "",
              (5, 0): "", (5, 1): "", (5, 2): "", (5, 3): ""}
    for (i, j), v in textes.items():
        t.cell(i, j).text = v
    t.cell(4, 0).text_frame.add_paragraph().text = "ligne deux"        # deux paragraphes dans la source
    for i in range(6):                                                # taille explicite partout (cellules vides comprises) : 11 pt
        for j in range(4):
            for para in t.cell(i, j).text_frame.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(11)
                para._p.get_or_add_endParaRPr().set("sz", "1100")
    c = t.cell(3, 1)                                                  # cellule vide stylée : fond et bordure
    c.fill.solid(); c.fill.fore_color.rgb = RGBColor(0xF5, 0xF7, 0xFA)
    ln = etree.Element(qn("a:lnB"), w="19050")                       # ordre du schéma : a:lnB AVANT a:solidFill (sinon
    c._tc.get_or_add_tcPr().insert(0, ln)                             # PowerPoint ignore le trait)
    etree.SubElement(etree.SubElement(ln, qn("a:solidFill")), qn("a:srgbClr")).set("val", "1D4274")
    prs.save(path)


def importer(tmp_path, absent=False):
    src = tmp_path / "cellules_vides.pptx"
    source_pptx(src)
    empreinte = hashlib.sha256(src.read_bytes()).hexdigest()
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True)
    modele, _ = conversion.convertir(r, src, None, "cellules_vides.pptx")
    if absent:   # 10. donnée réellement absente (valeur null, comme une source DataLoader sans point)
        next(x for x in table(modele)["content"]["rows"] if x["rowKey"] == "r1")["cells"]["c4"]["value"] = None
    p = projets.lire(r, projets.creer(r, modele, "Cellules vides synthetiques")["projectId"])
    assert hashlib.sha256(src.read_bytes()).hexdigest() == empreinte          # source jamais modifiée
    return r, p


def table(p):
    return next(e for s in p["slides"] for e in s["elements"] if e["kind"] == "table")


def valeur(e, r, c):
    return next(x for x in e["content"]["rows"] if x["rowKey"] == r)["cells"][c]["value"]


def test_import_cellules_vides_restent_vides_et_cas_distincts(tmp_path):
    _, p = importer(tmp_path)
    e = table(p)
    assert valeur(e, "r1", "c1") == ""                                   # 1. cellule vide simple
    assert valeur(e, "r2", "c1") == "" and valeur(e, "r2", "c2") is None # 2. fusion horizontale : origine vide, couverte null
    assert valeur(e, "r3", "c4") == "" and valeur(e, "r4", "c4") is None # 3. fusion verticale : origine vide, couverte null
    assert valeur(e, "r3", "c2") == ""                                   # 4. vide avec fond et bordure
    assert all(valeur(e, "r5", c) == "" for c in ("c1", "c2", "c3", "c4"))   # 5. plusieurs cellules vides
    assert valeur(e, "r1", "c2") == "Non renseigné"                       # 6. texte littéral conservé
    assert valeur(e, "r2", "c4") == ""                                   # 7. un espace seul : vide (aucune différence visible)
    assert valeur(e, "r1", "c3") == 0                                    # 8. zéro numérique, jamais vidé
    assert valeur(e, "r4", "c1") == "ligne un\nligne deux"               # paragraphes de la source gardés
    assert {"rowKey": "r2", "columnKey": "c1", "rowSpan": 1, "colSpan": 2} in e["content"]["merges"]
    assert {"rowKey": "r3", "columnKey": "c4", "rowSpan": 2, "colSpan": 1} in e["content"]["merges"]
    cs = e["style"]["columnStyles"]
    assert cs["c3"]["format"]["kind"] == "number"                        # colonne de nombres : les vides ne la déclassent pas
    assert all(x["cells"][c]["bindingId"] is None for x in e["content"]["rows"] for c in x["cells"] if x["cells"][c]["value"] in ("", None))
    assert all(h["heightPt"] == H for k, h in e["style"]["rowStyles"].items() if k != "r0")   # hauteurs de la source reprises


def test_export_pptx_cellules_vides_sans_texte_de_remplacement(tmp_path):
    r, p = importer(tmp_path, absent=True)
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})   # pas de source.pptx en dépôt (E4)
    assert rep.status_code == 200, rep.text
    t = next(sh for sh in Presentation(io.BytesIO(rep.content)).slides[0].shapes if sh.has_table).table
    texte = lambda i, j: "".join(x.text or "" for x in t.cell(i, j)._tc.iter(qn("a:t")))
    assert texte(1, 0) == "" and texte(2, 0) == "" and texte(3, 3) == "" and texte(3, 1) == "" and texte(5, 0) == ""
    assert texte(1, 1) == "Non renseigné"                                 # littéral de la source
    run = next(t.cell(1, 1)._tc.iter(qn("a:r")))
    assert run.find(qn("a:rPr")).get("i") == "0"                           # pas le style « absent » (italique gris)
    assert texte(1, 3) == "Non renseigné"                                 # vraie donnée absente : comportement historique
    assert next(t.cell(1, 3)._tc.iter(qn("a:r"))).find(qn("a:rPr")).get("i") == "1"
    assert all(texte(5, j) == "" for j in range(4))                        # ligne entièrement vide : vide
    assert texte(4, 0) == "ligne unligne deux" and len(t.cell(4, 0)._tc.findall(".//" + qn("a:br"))) == 1
    hauteurs = [round(row.height / 12700, 2) for row in t.rows]
    # aucune ligne agrandie artificiellement : les lignes faites de cellules vides ou courtes (r2, r3, r5) gardent la
    # hauteur de la source ; r1 (texte LITTÉRAL « Non renseigné » et donnée absente, 2 lignes dans 72 pt, comme dans
    # PowerPoint) et r4 (deux paragraphes dans la source) grandissent légitimement
    assert [hauteurs[k] for k in (2, 3, 5)] == [H, H, H], hauteurs
    assert hauteurs[1] > H and hauteurs[4] > H, hauteurs
