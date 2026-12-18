"""P7-20 — clôture : import puis réexport PowerPoint (données synthétiques ; le PPTX source n'est jamais modifié).
D1 : marges intérieures et ancrage lus dans a:tcPr (valeurs PowerPoint par défaut sinon), mêmes hauteurs de ligne que
PowerPoint, cadre ajusté. D2 : styles de tableau natifs résolus (définition du fichier, sinon famille « Style moyen 2 »),
format explicite prioritaire, style inconnu jamais inventé. D3 : formats déduits marqués auto ; résultat de formule."""
import io

import pytest
from fastapi.testclient import TestClient
from lxml import etree
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Pt

from config import Settings
from trame import conversion, export_tableaux, projets
from trame_api import creer_app

from test_p7_20_import_cellules_vides import H, importer, source_pptx, table

A2 = "{21E4AEA4-8DFA-4A89-87EB-49C32662AFE0}"   # Style moyen 2 - Accent 2 (identifiant vérifié dans PowerPoint réel)


def creer(tmp_path, construire, nom="source.pptx"):
    src = tmp_path / nom
    construire(src)
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    modele, _ = conversion.convertir(r, src, None, nom)
    return r, projets.lire(r, projets.creer(r, modele, "Cloture synthetique")["projectId"])


def exporter(r, p):
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                        json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    return rep.content, next(sh for sh in Presentation(io.BytesIO(rep.content)).slides[0].shapes if sh.has_table)


def hauteurs(sh):
    return [round(x.height / 12700, 2) for x in sh.table.rows]


def marges_xml(cellule):
    tc = cellule._tc.tcPr
    return tuple(round(int(tc.get(a)) / 12700, 2) for a in ("marT", "marR", "marB", "marL")) + (tc.get("anchor"),)


def tableau_simple(path, style=None, regler=None, lignes=4, colonnes=3, hauteur=21.6):
    prs = Presentation()
    t = prs.slides.add_slide(prs.slide_layouts[6]).shapes.add_table(lignes, colonnes, Pt(20), Pt(20), Pt(90 * colonnes), Pt(20)).table
    for i in range(lignes):
        t.rows[i].height = Pt(hauteur)
        for j in range(colonnes):
            t.cell(i, j).text = f"L{i}C{j}"
            for run in t.cell(i, j).text_frame.paragraphs[0].runs:
                run.font.size = Pt(11)
    if style:
        t._tbl.tblPr.find(qn("a:tableStyleId")).text = style
    if regler:
        regler(prs, t)
    prs.save(path)


# --- D1 : marges et ancrage -------------------------------------------------------------------------------------------
def test_d1_marges_natives_hauteurs_powerpoint_et_cadre(tmp_path):
    r, p = importer(tmp_path)
    e = table(p)
    assert e["style"]["cellPaddingPt"] == {"top": 3.6, "right": 7.2, "bottom": 3.6, "left": 7.2}   # défauts PowerPoint
    assert e["style"]["verticalAlign"] == "top"
    assert not any("paddingPt" in c for x in e["style"].get("cellStyles", {}).values() for c in x.values())
    assert e["layout"]["height"] * 540 >= 153.6                                    # cadre : hauteur du tableau affiché
    _, sh = exporter(r, p)
    assert hauteurs(sh) == [21.6, 33.6, 21.6, 21.6, 33.6, 21.6]                    # mesurées dans PowerPoint réel
    assert marges_xml(sh.table.cell(1, 2)) == (3.6, 7.2, 3.6, 7.2, "t")


def test_d1_marges_personnalisees_quatre_cotes_ancrages_fusion_hauteur_manuelle(tmp_path):
    def regler(prs, t):
        for i in range(4):
            for j in range(3):
                tc = t.cell(i, j)._tc.get_or_add_tcPr()
                for a, v in (("marT", 0), ("marR", 25400), ("marB", 0), ("marL", 25400)):
                    tc.set(a, str(v))
                tc.set("anchor", "ctr")
        tc = t.cell(2, 1)._tc.tcPr                                                  # 4 côtés différents + ancrage bas
        for a, v in (("marT", 12700), ("marR", 38100), ("marB", 63500), ("marL", 88900)):
            tc.set(a, str(v))
        tc.set("anchor", "b")
        t.cell(1, 0).merge(t.cell(1, 1))                                            # fusion avec marges de la source
        t.rows[3].height = Pt(50)                                                   # hauteur manuelle
        t.cell(3, 2).text = "texte long " * 12                                      # renvoi à la ligne
    r, p = creer(tmp_path, lambda x: tableau_simple(x, regler=regler))
    st = table(p)["style"]
    assert st["cellPaddingPt"] == {"top": 0, "right": 2, "bottom": 0, "left": 2} and st["verticalAlign"] == "middle"
    assert st["cellStyles"]["r2"]["c2"]["paddingPt"] == {"top": 1, "right": 3, "bottom": 5, "left": 7}
    assert st["cellStyles"]["r2"]["c2"]["verticalAlign"] == "bottom"
    _, sh = exporter(r, p)
    t = sh.table
    assert marges_xml(t.cell(2, 1)) == (1, 3, 5, 7, "b") and marges_xml(t.cell(1, 0)) == (0, 2, 0, 2, "ctr")
    h = hauteurs(sh)
    assert h[3] > 50                                                                 # texte long : plus haut que 50 pt
    n = export_tableaux.nombre_lignes(("texte long " * 12).strip(), 11, 90 - 4, "Calibri")
    assert h[3] == pytest.approx(max(50, n * 13.2), abs=0.05)                        # lignes × 1,2 em + marges nulles
    assert {"rowKey": "r1", "columnKey": "c1", "rowSpan": 1, "colSpan": 2} in table(p)["content"]["merges"]
    assert h[1] == pytest.approx(2 * 13.2, abs=0.01)   # fusion : python-pptx a réuni les 2 textes (2 paragraphes), marges 0


def test_d1_projet_sans_marges_inchange_a_l_export(tmp_path):
    r, p = importer(tmp_path)
    e = table(p)
    for k in ("cellPaddingPt", "verticalAlign"):                                     # projet antérieur : modèle historique
        e["style"].pop(k)
    p = projets.lire(r, projets.creer(r, p, "Ancien modele")["projectId"])
    _, sh = exporter(r, p)
    tc = sh.table.cell(1, 2)._tc.tcPr
    assert (tc.get("marL"), tc.get("marR"), tc.get("anchor")) == (str(91440), str(91440), "ctr")   # P11-07 : marge par défaut = 7,2 pt (0,1 po, comme PowerPoint) au lieu de 5 pt


# --- D2 : styles natifs -------------------------------------------------------------------------------------------------
def test_d2_style_moyen_2_accent_1_sans_definition_dans_le_fichier(tmp_path):
    r, p = importer(tmp_path)                                    # fichier python-pptx : style par défaut, définition absente
    st = table(p)["style"]
    assert st["rowStyles"]["r0"]["background"] == "#4F81BD" and st["rowStyles"]["r0"]["color"] == "#FFFFFF"
    assert [st["rowStyles"][f"r{n}"]["background"] for n in range(1, 6)] == ["#D0D8E8", "#E9EDF4"] * 2 + ["#D0D8E8"]
    assert st["bodyColor"] == "#000000" and st["borderColor"] == "#FFFFFF"
    assert st["border"] == {"widthPt": 1.0, "dash": "solid", "inner": "all", "outer": True}
    assert all(st["cellStyles"]["r0"][c]["borders"]["bottom"] == {"widthPt": 3.0, "dash": "solid", "color": "#FFFFFF"}
               for c in ("c1", "c2", "c3", "c4"))
    assert st["cellStyles"]["r3"]["c2"]["background"] == "#F5F7FA"                  # explicite prioritaire
    assert st["cellStyles"]["r3"]["c2"]["borders"]["bottom"]["color"] == "#1D4274"
    assert st["zebra"] is False and "#F5F7FA" not in [x.get("background") for x in st["rowStyles"].values()]


def test_d2_autre_accent_couleurs_du_theme(tmp_path):
    r, p = creer(tmp_path, lambda x: tableau_simple(x, style=A2))
    st = table(p)["style"]
    accent2 = "#C0504D"                                                              # accent2 du thème du fichier
    assert st["rowStyles"]["r0"]["background"] == accent2
    bandes = [st["rowStyles"][f"r{n}"]["background"] for n in (1, 2, 3)]
    assert bandes[0] == bandes[2] != bandes[1] and accent2 not in bandes
    _, sh = exporter(r, p)
    fond = lambda i: sh.table.cell(i, 0)._tc.tcPr.find(qn("a:solidFill")).find(qn("a:srgbClr")).get("val")   # noqa: E731
    assert "#" + fond(0) == accent2 and "#" + fond(1) == bandes[0]


def test_d2_definition_lue_dans_le_fichier_et_style_inconnu(tmp_path):
    PERSO = "{11111111-2222-3333-4444-555555555555}"
    def avec_definition(prs, t):
        part = next(rel.target_part for rel in prs.part.rels.values() if rel.reltype.endswith("/tableStyles"))
        xml = etree.fromstring(part.blob)
        s = etree.SubElement(xml, qn("a:tblStyle"), styleId=PERSO, styleName="Perso")
        whole = etree.SubElement(etree.SubElement(etree.SubElement(s, qn("a:wholeTbl")), qn("a:tcStyle")), qn("a:fill"))
        etree.SubElement(etree.SubElement(whole, qn("a:solidFill")), qn("a:srgbClr")).set("val", "112233")
        part._blob = etree.tostring(xml)
    r, p = creer(tmp_path, lambda x: tableau_simple(x, style=PERSO, regler=avec_definition), "perso.pptx")
    st = table(p)["style"]
    assert all(st["rowStyles"][f"r{n}"]["background"] == "#112233" for n in range(4))   # définition générique du fichier
    assert st["border"]["widthPt"] == 0                                                # aucun trait défini : aucun trait
    INCONNU = "{99999999-0000-0000-0000-000000000000}"
    (tmp_path / "b").mkdir()
    r2, p2 = creer(tmp_path / "b", lambda x: tableau_simple(x, style=INCONNU), "inconnu.pptx")
    e2 = table(p2)
    assert INCONNU in e2["description"] and "non reconnu" in e2["description"]       # perte signalée, rien d'inventé
    assert "#112233" not in str(e2["style"]) and e2["style"].get("bodyColor") == "#101828"


def test_d2_reimport_d_un_export_trame_sans_style_ni_signalement(tmp_path):
    r, p = importer(tmp_path)
    octets, _ = exporter(r, p)
    (tmp_path / "re").mkdir()
    r2, p2 = creer(tmp_path / "re", lambda x: x.write_bytes(octets), "reexport.pptx")
    e, e0 = table(p2), table(p)
    assert "non reconnu" not in e["description"]
    assert e["style"]["cellStyles"]["r3"]["c2"]["background"] == "#F5F7FA"             # mise en forme explicite reprise
    assert e["style"]["cellPaddingPt"] == e0["style"]["cellPaddingPt"]


# --- D3 : formats déduits -----------------------------------------------------------------------------------------------
def test_d3_formats_importes_marques_auto_et_resultat_de_formule(tmp_path):
    _, p = importer(tmp_path)
    st = table(p)["style"]
    assert st["columnStyles"]["c3"]["format"] == {"kind": "number", "decimals": 0, "currency": None, "auto": True}
    assert st["columnStyles"]["c1"]["format"] == {"kind": "text", "decimals": 0, "currency": None}   # texte : pas de marque
    auto = {"kind": "number", "decimals": 0, "currency": None, "auto": True}
    f = export_tableaux.format_affiche
    assert f({"value": 7.5, "formula": {"expr": "=C4*1,5"}}, auto)["decimals"] == 1      # résultat : jamais arrondi
    assert f({"value": 9.18, "formula": {"expr": "=C4*1,5"}}, auto)["decimals"] == 2
    assert f({"value": 1 / 3, "formula": {"expr": "=1/3"}}, auto)["decimals"] == 6        # limite du contrat
    assert f({"value": 7.5}, auto) is auto                                                # saisie : format de la cellule
    choisi = {"kind": "number", "decimals": 0, "currency": None}
    assert f({"value": 7.5, "formula": {"expr": "=x"}}, choisi) is choisi                 # format choisi : respecté


def test_d1_tableau_verrouille_cadre_trop_petit_marges_compactees(tmp_path):
    r, p = importer(tmp_path)
    e = table(p)
    e["locked"], e["layout"]["height"] = True, 146 / 540   # entre 139,2 pt (sans marge) et 153,6 pt (marges entières)
    p = projets.lire(r, projets.creer(r, p, "Verrouille")["projectId"])
    assert table(p)["layout"]["height"] == pytest.approx(146 / 540)              # jamais agrandi : verrouillé
    pad, h, deborde = export_tableaux.hauteurs(table(p), 146 - 1.0, [72.0] * 4)
    assert 0 < pad < export_tableaux.MARGE and not deborde                         # marges réduites, tout tient
    _, sh = exporter(r, p)
    m = marges_xml(sh.table.cell(1, 2))
    assert m[1] == 7.2 and m[3] == 7.2 and 0 < m[0] < 3.6 and m[0] == m[2]         # verticales compactées, pas les latérales
    assert sum(hauteurs(sh)) == pytest.approx(145.0, abs=0.1)   # cadre moins les demi-traits
