"""P10-17 — Surlignage généralisé : export PowerPoint NATIF (a:highlight, éditable ; sonde PowerPoint réelle du 23/11) et contrat Python.
Tableaux : cellStyles.highlightColor → a:rPr des passages de la cellule (jamais a:tcPr, le fond). Graphiques : titres d'axes (titleStyle),
graduations (labelStyle), étiquettes (dataLabels général et par série). Sans les nouvelles clés : XML strictement inchangé. Données synthétiques."""
from __future__ import annotations

import copy
import io

from lxml import etree
from pptx import Presentation
from pptx.oxml.ns import qn

from conftest import fixture_projet, sans_genres
from test_p10_11_d3_d5_export import graphe, export_complet, classeur, cache
from test_p10_11_import_echelle import importer  # noqa: F401
from trame import poc2

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
PTS = [("2026-01-01", 1.0), ("2026-02-01", 2.5), ("2026-03-01", 1.8), ("2026-04-01", 3.2)]


def chemins(xml):
    """[(couleur, chemin des 6 ancêtres)] de chaque a:highlight."""
    out = []
    for h in xml.iter(A + "highlight"):
        c, e = [], h.getparent()
        while e is not None and len(c) < 6:
            c.append(etree.QName(e).localname)
            e = e.getparent()
        out.append((h[0].get("val"), "/".join(reversed(c))))
    return out


def test_graphique_sans_nouvelles_cles_xml_inchange_puis_surlignages_natifs(tmp_path):
    r, m, ch = graphe(tmp_path, [PTS, PTS[::-1]], {"timeScale": "index", "labelFormat": "monthYear", "title": "Mois"}, "column", nom="h")
    ch["style"]["axisY"]["title"] = "Valeur"
    ch["style"]["dataLabels"] = {"show": True, "position": "auto", "content": "value", "format": None}
    xml0, wb0 = export_complet(r, m)
    assert chemins(xml0) == []                                                                       # ancien graphique : aucun surlignage
    base = etree.tostring(xml0)
    # mêmes réglages + surlignages (et style complet d'un titre d'axe)
    ch["style"]["axisX"]["titleStyle"] = {"highlightColor": "#FF00FF", "bold": True, "italic": True, "fontSizePt": 14, "color": "#C00000"}
    ch["style"]["axisY"]["labelStyle"] = {"highlightColor": "#FFC000"}
    ch["style"]["dataLabels"]["highlightColor"] = "#00FFFF"
    ch["style"]["seriesStyles"]["s2"]["dataLabels"] = {"highlightColor": "#00FF00"}
    err = []
    poc2.erreurs_element(ch, err.append)
    assert err == []
    xml1, wb1 = export_complet(r, m)
    h = chemins(xml1)
    assert ("FF00FF", "title/tx/rich/p/r/rPr") in h
    assert ("FFC000", "plotArea/valAx/txPr/p/pPr/defRPr") in h and not any(p.endswith("catAx/txPr/p/pPr/defRPr") for _, p in h)
    dl = sorted(c for c, p in h if p.endswith("dLbls/txPr/p/pPr/defRPr"))
    assert dl == ["00FF00", "00FFFF"], h                                                              # série 1 : général ; série 2 : la sienne
    rpr = next(x for x in xml1.iter(A + "highlight") if x[0].get("val") == "FF00FF").getparent()
    assert rpr.get("sz") == "1400" and rpr.get("b") == "1" and rpr.get("i") == "1"                    # vocabulaire du titre conservé
    assert [etree.QName(n).localname for n in rpr] == ["solidFill", "highlight", "latin", "ea", "cs"]   # ordre du schéma
    assert classeur(wb1) == classeur(wb0) and cache(xml1, 0, "val") == cache(xml0, 0, "val") and cache(xml1, 1, "cat") == cache(xml0, 1, "cat")
    # retirer les clés : retour EXACT à l'ancien XML
    for k in ("titleStyle",):
        del ch["style"]["axisX"][k]
    del ch["style"]["axisY"]["labelStyle"], ch["style"]["dataLabels"]["highlightColor"], ch["style"]["seriesStyles"]["s2"]["dataLabels"]
    xml2, _ = export_complet(r, m)
    assert etree.tostring(xml2) == base


def test_contrat_python_cles_facultatives(tmp_path):
    r, m, ch = graphe(tmp_path, [PTS], {"timeScale": "index", "labelFormat": "monthYear"}, "line", nom="c")
    for chemin, valeur, ok in ((("dataLabels",), {"show": True, "highlightColor": "#ABCDEF"}, True), (("dataLabels",), {"show": True, "highlightColor": "jaune"}, False),
                               (("axisX", "titleStyle"), {"highlightColor": "#ABCDEF", "underline": True}, True), (("axisY", "titleStyle"), {"inconnue": 1}, False),
                               (("axisY", "titleStyle"), {"fontSizePt": 4001}, False), (("seriesStyles", "s1", "dataLabels"), {"highlightColor": "#123456"}, True)):
        x = copy.deepcopy(ch)
        cible = x["style"]
        for k in chemin[:-1]:
            cible = cible.setdefault(k, {})
        cible[chemin[-1]] = valeur
        err = []
        poc2.erreurs_element(x, err.append)
        assert (err == []) == ok, (chemin, valeur, err)


def test_tableau_cellule_surlignee_passages_natifs_fond_intact(client, enregistrer):
    p = sans_genres(fixture_projet(), "chart")
    t = next(e for s in p["slides"] for e in s["elements"] if e["kind"] == "table")
    rk, ck = t["content"]["rows"][0]["rowKey"], t["content"]["columns"][1]["columnKey"]

    def exporter(projet):
        q = enregistrer(projet)
        rep = client.post(f"/api/projets/{q['projectId']}/export.pptx", json={"revision": q["trame"]["revision"]})
        assert rep.status_code == 200, rep.text
        prs = Presentation(io.BytesIO(rep.content))
        sl = next(s for s in prs.slides if any(sh.has_table for sh in s.shapes))
        return next(sh for sh in sl.shapes if sh.has_table).table, rep.content
    t0, blob0 = exporter(copy.deepcopy(p))
    assert b"a:highlight" not in blob0 and not any(t0.cell(i, j)._tc.find(".//" + qn("a:highlight")) is not None for i in range(len(t0.rows)) for j in range(len(t0.columns)))
    t["style"].setdefault("cellStyles", {}).setdefault(rk, {}).setdefault(ck, {})["highlightColor"] = "#FFFF00"
    err = []
    poc2.erreurs_element(t, err.append)
    assert err == []
    t1, _ = exporter(p)
    lignes = [i for i in range(len(t1.rows))]
    cibles = [(i, j) for i in lignes for j in range(len(t1.columns)) if t1.cell(i, j)._tc.find(".//" + qn("a:highlight")) is not None]
    assert len(cibles) == 1
    i, j = cibles[0]
    c1, c0 = t1.cell(i, j), t0.cell(i, j)
    assert c1.text_frame.text == c0.text_frame.text                                                    # texte affiché identique
    assert all(r._r.find(qn("a:rPr")).find(qn("a:highlight"))[0].get("val") == "FFFF00" for r in c1.text_frame.paragraphs[0].runs)
    assert etree.tostring(c1._tc.tcPr) == etree.tostring(c0._tc.tcPr)                                   # a:tcPr (fond, traits) inchangé
