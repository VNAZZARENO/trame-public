"""P6-25 — tableaux exportés en VRAIS tableaux PowerPoint (jamais en image) : valeurs formatées (parité E1), fusions,
largeurs, hauteurs, bordures résolues, fonds, polices, alignements, « Non renseigné », dernières valeurs
automatisées et description accessible (E5), aucun style de tableau PowerPoint hérité. Données synthétiques."""
from __future__ import annotations

import io

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

from conftest import fixture_projet, sans_genres

NNBSP, NBSP = " ", " "


def exporter(client, enregistrer):
    p = enregistrer(sans_genres(fixture_projet(), "chart"))
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    return p, Presentation(io.BytesIO(rep.content))


def texte(t, i, j):
    return t.cell(i, j).text_frame.text


def ln(cell, cote):
    return cell._tc.tcPr.find(qn({"left": "a:lnL", "right": "a:lnR", "top": "a:lnT", "bottom": "a:lnB"}[cote]))


def test_tableaux_natifs_valeurs_fusions_styles(client, enregistrer):
    p, prs = exporter(client, enregistrer)
    s2 = list(prs.slides)[1]
    tabs = [sh for sh in s2.shapes if sh.has_table]
    assert [sh.shape_type for sh in s2.shapes] == [MSO_SHAPE_TYPE.TABLE, MSO_SHAPE_TYPE.TABLE]   # jamais une image
    t1, t2 = tabs[0].table, tabs[1].table
    # tableau 1 : formats de colonne (pourcentage en points, euros), en-tête explicite, fusion sur deux colonnes
    assert [texte(t1, 0, j) for j in range(3)] == ["Fonds", "Perf.", "Encours"]
    assert texte(t1, 1, 1) == f"4,35{NNBSP}%" and texte(t1, 1, 2) == f"1{NNBSP}234{NNBSP}568{NBSP}€" and texte(t1, 2, 1) == f"-1,20{NNBSP}%"
    assert t1.cell(3, 0).is_merge_origin and t1.cell(3, 0).span_width == 2 and t1.cell(3, 1).is_spanned
    entete = t1.cell(0, 0)
    run = entete.text_frame.paragraphs[0].runs[0]
    assert run.font.bold is True and str(run.font.color.rgb) == "FFFFFF"
    assert entete._tc.tcPr.find(qn("a:solidFill")).find(qn("a:srgbClr")).get("val") == "1D4274"
    tblPr = t1._tbl.tblPr
    assert tblPr.get("firstRow") == "0" and tblPr.get("bandRow") == "0"
    assert tblPr.find(qn("a:tableStyleId")).text == "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"
    assert ln(t1.cell(1, 1), "left").find(qn("a:solidFill")) is not None and ln(t1.cell(1, 1), "left").get("w") == str(12700)   # inner all
    # tableau 2 : dates (ISO et française), valeur reliée, absent, vide, police / italique / ancrage par cellule
    assert [texte(t2, 1, 0), texte(t2, 2, 0)] == ["31/08/2026", "31/07/2026"]
    assert texte(t2, 1, 1) == "108,31" and texte(t2, 2, 2) == ""
    absent = t2.cell(2, 1).text_frame.paragraphs[0].runs[0]
    assert absent.text == "Non renseigné" and absent.font.italic is True and str(absent.font.color.rgb) == "837E8C"
    v = t2.cell(1, 1)
    r = v.text_frame.paragraphs[0].runs[0]
    assert r.font.name == "Georgia" and r.font.italic is True and v._tc.tcPr.get("anchor") == "b"
    assert v.text_frame.paragraphs[0]._pPr.get("algn") == "r" and t2.cell(1, 0).text_frame.paragraphs[0]._pPr.get("algn") == "ctr"
    # largeurs : 20 % fixe, reste à parts égales ; hauteur imposée de la ligne d'en-tête (24 pt) ; fond de ligne
    total = sum(c.width for c in t2.columns)
    assert abs(t2.columns[0].width / total - 0.2) < 0.001 and abs(t2.columns[1].width - t2.columns[2].width) <= 1
    assert t2.rows[0].height == 24 * 12700
    assert t2.cell(0, 2)._tc.tcPr.find(qn("a:solidFill")).find(qn("a:srgbClr")).get("val") == "EEF2F6"
    # bordures : trait posé (2 pt, tirets, rouge) des deux côtés de l'arête ; intérieur « horizontal » = pas de verticale
    for cell, cote in ((t2.cell(1, 1), "bottom"), (t2.cell(2, 1), "top")):
        b = ln(cell, cote)
        assert b.get("w") == str(2 * 12700) and b.find(qn("a:prstDash")).get("val") == "dash"
        assert b.find(qn("a:solidFill")).find(qn("a:srgbClr")).get("val") == "B42318"
    assert ln(t2.cell(1, 0), "right").find(qn("a:noFill")) is not None
    assert ln(t2.cell(0, 0), "top").get("w") == str(int(0.5 * 12700))
    # E5 : dernière valeur automatisée figée, description accessible
    descr = tabs[1]._element.find(".//" + qn("p:cNvPr")).get("descr")
    assert "Données TRAME figées" in descr and "31/08/2026" in descr
    assert tabs[0]._element.find(".//" + qn("p:cNvPr")).get("descr") is None


def test_rapport_tableaux_exportables(client, enregistrer):
    p = enregistrer(sans_genres(fixture_projet(), "chart"))
    rap = client.post(f"/api/projets/{p['projectId']}/export/rapport", json={"revision": p["trame"]["revision"]}).json()
    assert rap["exportable"] and rap["parGenre"]["table"] == 2
    assert not [a for a in rap["avertissements"] if a["code"] == "genre-non-exporte" and a["elementId"] in ("el-tableau", "el-tableau2")]
