"""P7-20 — dernier correctif de fidélité PowerPoint (import puis réexport) : hauteur de la ligne d'en-tête, décimales
écrites dans la source (« 0 » reste « 0 », « 5 » reste « 5 »), alignement de la source, fond et traits EXPLICITES d'une
cellule (a:tcPr). Le style de tableau du thème n'est pas résolu (hors périmètre, documenté). Données synthétiques."""
import io

from fastapi.testclient import TestClient
from lxml import etree
from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Pt

from config import Settings
from trame import conversion, projets
from trame_api import creer_app

from test_p7_20_import_cellules_vides import H, importer, source_pptx, table, valeur


def source_formats(path, entete=True):
    prs = Presentation()
    t = prs.slides.add_slide(prs.slide_layouts[6]).shapes.add_table(4, 4, Pt(20), Pt(20), Pt(360), Pt(100)).table
    t.first_row = entete
    for i, h in enumerate((26.0, 20.0, 20.0, 20.0)):
        t.rows[i].height = Pt(h)
    textes = [["Libellé", "Entier", "Mixte", "Taux"],
              ["a", "0", "1,25", "2,5 %"],
              ["b", "5", "2", "10 %"],
              ["c", "12", "1 234,5", "0,75 %"]]
    for i, ligne in enumerate(textes):
        for j, v in enumerate(ligne):
            t.cell(i, j).text = v
    for i in range(1, 4):                                   # colonne « Taux » alignée à droite DANS la source
        t.cell(i, 3).text_frame.paragraphs[0].alignment = PP_ALIGN.RIGHT
    t.cell(2, 1).text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER     # une cellule centrée dans une colonne à gauche
    tc = t.cell(0, 2)._tc.get_or_add_tcPr()                 # en-tête : trait gauche retiré explicitement, trait bas pointillé
    etree.SubElement(tc, qn("a:lnL"), w="12700").append(etree.Element(qn("a:noFill")))
    ln = etree.SubElement(tc, qn("a:lnB"), w="25400")
    etree.SubElement(etree.SubElement(ln, qn("a:solidFill")), qn("a:srgbClr")).set("val", "C00000")
    etree.SubElement(ln, qn("a:prstDash")).set("val", "sysDot")
    t.cell(3, 0)._tc.get_or_add_tcPr().set("anchor", "b")      # ancrage vertical explicite
    prs.save(path)


def creer(tmp_path, construire, nom):
    src = tmp_path / nom
    construire(src)
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    modele, _ = conversion.convertir(r, src, None, nom)
    return r, projets.lire(r, projets.creer(r, modele, "Fidelite synthetique")["projectId"])


def exporter(r, p):
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                        json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    return next(sh for sh in Presentation(io.BytesIO(rep.content)).slides[0].shapes if sh.has_table).table


def texte(t, i, j):
    return "".join(x.text or "" for x in t.cell(i, j)._tc.iter(qn("a:t")))


def test_hauteur_entete_et_cellule_stylee_reprises(tmp_path):
    r, p = importer(tmp_path)
    e, st = table(p), table(p)["style"]
    assert e["content"]["rows"][0]["rowKey"] == "r0" and st["showHeader"] is False
    assert {k: v["heightPt"] for k, v in st["rowStyles"].items()} == {f"r{n}": H for n in range(6)}   # en-tête compris
    assert st["cellStyles"]["r3"]["c2"] == {"background": "#F5F7FA",                                  # fond et trait explicites
                                            "borders": {"bottom": {"widthPt": 1.5, "dash": "solid", "color": "#1D4274"}}}
    assert [(r, c) for r, x in st["cellStyles"].items() for c, v in x.items() if "background" in v] == [("r3", "c2")]   # seul fond explicite
    assert all(st["cellStyles"]["r0"][c]["borders"] == {"bottom": {"widthPt": 3.0, "dash": "solid", "color": "#FFFFFF"}}
               for c in ("c1", "c2", "c3", "c4"))   # clôture D2 : filet d'en-tête du style PowerPoint (Style moyen 2)
    assert st["columnStyles"]["c3"]["format"] == {"kind": "number", "decimals": 0, "currency": None, "auto": True}   # « 0 », « 5 » ; D3 : déduit
    assert valeur(e, "r1", "c3") == 0 and valeur(e, "r3", "c3") == 5                                    # valeurs brutes
    assert all(cs["align"] == "left" for cs in st["columnStyles"].values())   # source sans alignement : à gauche (PowerPoint)
    t = exporter(r, p)
    assert [round(x.height / 12700, 2) for x in t.rows][0] == H                                        # en-tête : 21,6 pt
    assert texte(t, 1, 2) == "0" and texte(t, 3, 2) == "5"                                             # jamais « 0,00 »
    tcpr = t.cell(3, 1)._tc.tcPr
    assert tcpr.find(qn("a:solidFill")).find(qn("a:srgbClr")).get("val").upper() == "F5F7FA"
    ln = tcpr.find(qn("a:lnB"))
    assert ln.get("w") == "19050" and ln.find(qn("a:solidFill")).find(qn("a:srgbClr")).get("val").upper() == "1D4274"
    assert t.cell(1, 2).text_frame.paragraphs[0]._p.pPr.get("algn") == "l"


def test_decimales_alignements_et_traits_d_en_tete(tmp_path):
    r, p = creer(tmp_path, source_formats, "formats.pptx")
    e, st = table(p), table(p)["style"]
    cs, cel = st["columnStyles"], st.get("cellStyles", {})
    assert [cs[k]["format"]["decimals"] for k in ("c2", "c3", "c4")] == [0, 2, 2]
    assert cel["r2"]["c3"]["format"]["decimals"] == 0 and cel["r3"]["c3"]["format"]["decimals"] == 1   # « 2 », « 1 234,5 »
    assert cel["r1"]["c4"]["format"]["decimals"] == 1 and cel["r2"]["c4"]["format"]["decimals"] == 0   # « 2,5 % », « 10 % »
    assert "format" not in cel.get("r1", {}).get("c3", {})                                             # « 1,25 » : colonne
    assert [valeur(e, x, "c3") for x in ("r1", "r2", "r3")] == [1.25, 2, 1234.5]                      # valeurs brutes
    assert (cs["c1"]["align"], cs["c2"]["align"], cs["c4"]["align"]) == ("left", "left", "right")
    assert cel["r2"]["c2"]["align"] == "center" and cel["r3"]["c1"] == {"verticalAlign": "bottom"}
    assert cel["r0"]["c3"]["borders"] == {"left": {"widthPt": 0, "dash": "solid", "color": None},
                                          "bottom": {"widthPt": 2.0, "dash": "dotted", "color": "#C00000"}}
    assert st["rowStyles"]["r0"]["heightPt"] == 26.0 and st["rowStyles"]["r0"]["bold"] is True
    t = exporter(r, p)
    assert [texte(t, i, 2).replace("\u202f", " ") for i in (1, 2, 3)] == ["1,25", "2", "1 234,5"]   # séparateur TRAME : espace fine
    assert [texte(t, i, 1) for i in (1, 2, 3)] == ["0", "5", "12"]
    assert t.cell(3, 0)._tc.tcPr.get("anchor") == "b" and t.cell(1, 0)._tc.tcPr.get("anchor") == "t"   # clôture D1 : défaut PowerPoint (haut)
    assert [texte(t, i, 3) for i in (1, 2, 3)] == ["2,5", "10", "0,75"]   # « % » de la source NON repris : écart documenté


def test_sans_ligne_d_en_tete_inchange(tmp_path):
    r, p = creer(tmp_path, lambda x: source_formats(x, entete=False), "sans_entete.pptx")
    e, st = table(p), table(p)["style"]
    assert e["content"]["rows"][0]["cells"]["c1"]["value"] == "Libellé" and st["rowStyles"]["r0"]["heightPt"] == 26.0
    assert st["rowStyles"]["r0"].get("background") == "#D0D8E8" and "color" not in st["rowStyles"]["r0"]   # clôture D2 : 1re bande du style, pas d'en-tête
