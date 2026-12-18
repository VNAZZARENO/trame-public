"""P10-08 correctifs finaux — export / import PowerPoint. D1 : OFF général = aucune étiquette native, réglages individuels gardés dans le modèle.
D2 : réimport — formats, unités et couleurs EFFECTIFS de chaque série (pas ceux de la 1re série), % littéral / échappé / vrai % Excel, aller-retour
répété, valeurs intactes. D3 : petit graphique à grandes étiquettes = avertissement + étiquettes non écrites (comme le rendu TRAME), modèle intact.
Nuage de points : étiquettes natives. Données synthétiques."""
import io
import json
import os
import re
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from trame import export_graphiques as eg, export_formats as F, projets
from trame_api import creer_app
from test_p10_01_composants_graphiques import NS, par_nom, exporter, graphes_xml
from test_p10_06_d4_reimport import modele, reimporter, reecrire

PREUVES = os.environ.get("TRAME_P6_AUDIT_DIR")
VALEURS = ([1.25, -2.5, 0.0, 3.0], [3.5, 0.0, -1.75, 2.25])


def dlbls(g):
    return [ser.find("c:dLbls", NS) for ser in g.iter("{%s}ser" % NS["c"])]


def val(n, tag):
    x = None if n is None else n.find(f"c:{tag}", NS)
    return None if x is None else x.get("val")


def effectif(el):
    """Ce que TRAME dessine pour chaque série : affichée, code de format effectif (format propre, sinon celui de l'axe), couleur effective."""
    st = el["style"]
    out = []
    for s in el["content"]["series"]:
        dl = eg.etiquettes(st, s["seriesKey"])
        couleur = dl["color"] or (st.get("seriesStyles") or {}).get(s["seriesKey"], {}).get("color")
        out.append({"show": dl["show"], "format": F.format_excel(eg.format_etiquette(dl["format"], (st.get("axisY") or {}).get("format"))) if dl["show"] else None,
                    "texte": [F.format_nombre(p["y"], eg.format_etiquette(dl["format"], (st.get("axisY") or {}).get("format"))).replace(" ", " ").replace(" ", " ")
                              for p in s["cachedPoints"]] if dl["show"] else None,
                    "couleur": (couleur or "").upper() if dl["show"] else None})
    return out


def regler(m, glob, par_serie, labels=None, nom="COL"):
    col = par_nom(m)[nom]
    for s, v in zip(col["content"]["series"], VALEURS):
        for p, y in zip(s["cachedPoints"], v):
            p["y"] = y
    col["style"]["dataLabels"] = dict({"show": True, "position": "auto", "content": "value", "format": None, "fontSizePt": 10, "color": None, "lastPointOnly": False}, **glob)
    for k, d in par_serie.items():
        col["style"]["seriesStyles"][k]["dataLabels"] = d
    for s, lab in zip(col["content"]["series"], labels or ()):
        s["label"] = lab
    return col


CAS = {
    "pourcent_nombre": ({"format": {"kind": "percent", "decimals": 2, "currency": None}, "color": "#AA3300"},
                        {"s2": {"format": {"kind": "number", "decimals": 1, "currency": None}, "color": "#445566"}}, None),
    "devise_nombre": ({"format": {"kind": "currency", "decimals": 2, "currency": "EUR"}}, {"s2": {"format": {"kind": "number", "decimals": 0, "currency": None}}}, None),
    "deux_devises": ({"format": {"kind": "currency", "decimals": 1, "currency": "EUR"}}, {"s2": {"format": {"kind": "currency", "decimals": 1, "currency": "USD"}}}, None),
    "couleur_perso_et_serie": ({"color": None}, {"s1": {"color": "#AA3300"}}, None),
    "ordre_inverse": ({"format": {"kind": "number", "decimals": 1, "currency": None}}, {"s2": {"format": {"kind": "percent", "decimals": 1, "currency": None}, "color": "#AA3300"}}, None),
    "premiere_masquee": ({"format": {"kind": "bps", "decimals": 0, "currency": None}, "color": "#123456"}, {"s1": {"show": False}, "s2": {"color": "#654321"}}, None),
    "meme_nom": ({"format": {"kind": "percent", "decimals": 1, "currency": None}}, {"s2": {"format": {"kind": "number", "decimals": 2, "currency": None}, "color": "#445566"}}, ("Fonds", "Fonds")),
    "format_axe": ({"format": None}, {"s2": {"format": {"kind": "percent", "decimals": 1, "currency": None}}}, None),
}


def test_d2_formats_couleurs_independants_aller_retour_repete(tmp_path):
    bilan = {}
    for nom, (glob, par_serie, labels) in CAS.items():
        r, m = modele(tmp_path)
        col = regler(m, glob, par_serie, labels)
        ref = effectif(col)
        un = exporter(r, m)
        m1 = reimporter(r, un, tmp_path, f"{nom}_1.pptx")
        e1 = effectif(par_nom(m1)["COL"])
        m2 = reimporter(r, exporter(r, m1), tmp_path, f"{nom}_2.pptx")
        e2 = effectif(par_nom(m2)["COL"])
        bilan[nom] = {"original": ref, "reimport_1": e1, "reimport_2": e2,
                      "dataLabels_1": par_nom(m1)["COL"]["style"].get("dataLabels"),
                      "parSerie_1": {k: v.get("dataLabels") for k, v in par_nom(m1)["COL"]["style"]["seriesStyles"].items() if v.get("dataLabels")}}
        if PREUVES and nom == "pourcent_nombre":
            Path(PREUVES, "p10_08_d2_pourcent_nombre.pptx").write_bytes(un)
        for e in (m1, m2):
            assert [[p["y"] for p in s["cachedPoints"]] for s in par_nom(e)["COL"]["content"]["series"]] == [list(v) for v in VALEURS], nom   # valeurs intactes
        assert e1 == ref and e2 == ref, (nom, ref, e1, e2)
    if PREUVES:
        Path(PREUVES, "p10_08_d2_comparaison_par_serie.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")


def _numfmts(code_s1, code_s2):
    def f(octets):
        x = octets.decode("utf-8")
        codes = iter([code_s1, code_s2])
        return re.sub(r'(<c:dLbls>(?:(?!</c:dLbls>).)*?<c:numFmt formatCode=")[^"]*(")', lambda mm: mm.group(1) + next(codes).replace('"', "&quot;") + mm.group(2), x, count=2, flags=re.S).encode("utf-8")
    return f


def test_d2_pourcentages_litteral_echappe_et_vrai_pourcentage(tmp_path):
    r, m = modele(tmp_path)
    regler(m, {"format": {"kind": "number", "decimals": 1, "currency": None}}, {})
    contenu = exporter(r, m)
    z = zipfile.ZipFile(io.BytesIO(contenu))
    from lxml import etree
    slide, rels = etree.fromstring(z.read("ppt/slides/slide1.xml")), etree.fromstring(z.read("ppt/slides/_rels/slide1.xml.rels"))
    cible = {x.get("Id"): x.get("Target") for x in rels}
    gf = next(f for f in slide.iter("{%s}graphicFrame" % NS["p"]) if f.find(".//p:cNvPr", NS).get("name") == "COL")
    chemin = "ppt/" + cible[gf.find(".//c:chart", NS).get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")].replace("../", "")
    resultats = {}
    for nom, (c1, c2) in {"litteral_echappe": ('0.0" %"', "0.0\\%"), "vrai_pourcent_et_nombre": ("0.0%", "#,##0.00"),
                          "sections": ('0.0" %";-0.0" %";0" %"', '#,##0.0;[Red]-#,##0.0')}.items():
        m1 = reimporter(r, reecrire(contenu, chemin, _numfmts(c1, c2)), tmp_path, nom + ".pptx")
        col = par_nom(m1)["COL"]
        e = effectif(col)
        resultats[nom] = {"effectif": e, "dataLabels": col["style"].get("dataLabels"), "description": col.get("description")}
        assert [[p["y"] for p in s["cachedPoints"]] for s in col["content"]["series"]] == [list(v) for v in VALEURS]
        if nom == "litteral_echappe":   # % littéral ET échappé : points de %, valeur inchangée
            assert e[0]["texte"][0] == "1,3 %" and e[1]["texte"][0] == "3,5 %", e
        elif nom == "vrai_pourcent_et_nombre":   # vrai % Excel sur des valeurs non converties : pas d'unité % affichée en silence, écart signalé
            assert "%" not in "".join(e[0]["texte"]) and "format % des étiquettes non repris" in col["description"], e
            assert e[1]["texte"][0] == "3,50", e
        else:   # plusieurs sections : 1re section
            assert e[0]["texte"][0] == "1,3 %" and e[1]["texte"][0] == "3,5", e
    if PREUVES:
        Path(PREUVES, "p10_08_d2_formats_pourcent.json").write_text(json.dumps(resultats, ensure_ascii=False, indent=1), encoding="utf-8")


def test_d1_off_general_aucune_etiquette_native_reglages_conserves(tmp_path):
    r, m = modele(tmp_path)
    col = regler(m, {"color": "#AA3300", "hideAll": True}, {"s1": {"show": True, "position": "center"}, "s2": {"show": False}})
    p = projets.lire(r, projets.creer(r, m, "D1")["projectId"])
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200
    _, g = graphes_xml(zipfile.ZipFile(io.BytesIO(rep.content)))
    assert all(d is None or val(d, "showVal") != "1" for d in dlbls(g["COL"]))                    # aucune étiquette active
    apres = projets.lire(r, p["projectId"])
    e = next(x for s in apres["slides"] for x in s["elements"] if x["elementId"] == col["elementId"])
    assert e["style"]["seriesStyles"]["s1"]["dataLabels"] == {"show": True, "position": "center"} and e["style"]["dataLabels"]["hideAll"] is True
    # contrat (parité contrats.js) : hideAll est un réglage GÉNÉRAL seulement, refusé sur une série
    import pytest
    col["style"]["seriesStyles"]["s2"]["dataLabels"] = {"hideAll": True}
    with pytest.raises(projets.ProjetInvalide, match="hideAll"):
        projets.creer(r, m, "D1 refus")


def test_d3_petit_graphique_export_avertissement_sans_etiquette_puis_normal(tmp_path):
    r, m = modele(tmp_path)
    col = regler(m, {"fontSizePt": 28, "format": {"kind": "percent", "decimals": 2, "currency": None}}, {})
    normal = dict(col["layout"])
    col["layout"].update(width=120 / 960, height=100 / 540)
    avant = json.dumps(col, sort_keys=True)
    p = projets.lire(r, projets.creer(r, m, "D3")["projectId"])
    client = TestClient(creer_app(r))
    corps = {"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]}
    rapport = client.post(f"/api/projets/{p['projectId']}/export/rapport", json=corps).json()
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json=corps)
    assert rep.status_code == 200 and rapport["exportable"] is True
    codes = [(a["niveau"], a["code"], a.get("elementId")) for a in rapport["avertissements"]]
    assert ("avertissement", "etiquettes-masquees", col["elementId"]) in codes, codes
    _, g = graphes_xml(zipfile.ZipFile(io.BytesIO(rep.content)))
    assert all(d is None or val(d, "showVal") != "1" for d in dlbls(g["COL"]))
    assert json.dumps(col, sort_keys=True) == avant                                                # modèle intact
    if PREUVES:
        Path(PREUVES, "p10_08_d3_petit_28pt.pptx").write_bytes(rep.content)
    # correction volontaire : graphique remis à sa taille, étiquettes 9 pt -> étiquettes natives, aucun avertissement
    col["layout"].update(normal)
    col["style"]["dataLabels"]["fontSizePt"] = 9
    contenu = exporter(r, m)
    _, g = graphes_xml(zipfile.ZipFile(io.BytesIO(contenu)))
    assert all(val(d, "showVal") == "1" for d in dlbls(g["COL"]))
    if PREUVES:
        Path(PREUVES, "p10_08_d3_corrige_lisible.pptx").write_bytes(contenu)


def test_nuage_etiquettes_natives_coordonnees_intactes(tmp_path):
    from test_p10_01_composants_graphiques import reglages
    from trame import conversion
    r, m = modele(tmp_path)
    col = par_nom(m)["COL"]
    col["content"] = {"chartType": "scatter", "xKind": "number", "series": [
        {"seriesKey": "s1", "label": "Nuage A", "bindingId": col["content"]["series"][0]["bindingId"], "cachedPoints": [{"x": 1, "y": 2}, {"x": 2, "y": -3.5}, {"x": 3, "y": 0}]}]}
    col["bindings"] = col["bindings"][:1]
    col["style"]["seriesStyles"] = {"s1": {"color": "#2A78D6"}}
    col["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "number", "decimals": 1, "currency": None}}
    col["style"]["dataLabels"] = {"show": True, "position": "below", "content": "value", "format": {"kind": "number", "decimals": 2, "currency": None},
                                  "fontSizePt": 12, "color": "#445566", "lastPointOnly": False}
    contenu = exporter(r, m)
    _, g = graphes_xml(zipfile.ZipFile(io.BytesIO(contenu)))
    (d,) = dlbls(g["COL"])
    assert val(d, "dLblPos") == "b" and val(d, "showVal") == "1" and d.find("c:numFmt", NS).get("formatCode") == "#,##0.00"
    rpr = d.find("c:txPr/a:p/a:pPr/a:defRPr", NS)
    assert rpr.get("sz") == "1200" and rpr.find("a:solidFill/a:srgbClr", NS).get("val") == "445566"
    xs = [float(v) for v in g["COL"].xpath(".//c:ser/c:xVal//c:v/text()", namespaces=NS)]
    ys = [float(v) for v in g["COL"].xpath(".//c:ser/c:yVal//c:v/text()", namespaces=NS)]
    assert xs == [1, 2, 3] and ys == [2, -3.5, 0]
    if PREUVES:
        Path(PREUVES, "p10_08_nuage.pptx").write_bytes(contenu)
