"""P10-07 — export PowerPoint natif des légendes et des noms de séries, réimportation, modification dans PowerPoint (simulée sur le XML et le
classeur embarqué), cohérence nom / cache / classeur, graphiques historiques inchangés, parité JS/Python des largeurs de légende.
Données synthétiques ; PowerPoint réel : voir la recette séparée du lot."""
import io
import re
import zipfile

from lxml import etree
from openpyxl import load_workbook

from trame import export_graphiques as eg
from test_p10_01_composants_graphiques import NS, par_nom, exporter, graphes_xml
from test_p10_06_d4_reimport import modele, reimporter, reecrire

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
STYLE = {"bold": True, "italic": True, "underline": True, "color": "#CC0000", "fontSizePt": 14, "fontFamily": "Arial", "highlightColor": "#FFFF00"}
NOM = "MSCI World – EUR"


def preparer(tmp_path, avec_style=True, labels=(NOM, "CAC 40 INDEX")):
    r, m = modele(tmp_path)
    col = par_nom(m)["COL"]
    col["style"].update(showLegend=True, legendPosition="right")
    col["style"].pop("layout", None)
    if avec_style:
        col["style"]["legendStyle"] = dict(STYLE)
    for s, lab in zip(col["content"]["series"], labels):
        s["label"] = lab
    return r, m, col


def noms_xml(g):
    return [(ser.findtext("c:tx/c:strRef/c:strCache/c:pt/c:v", namespaces=NS), ser.findtext("c:tx/c:strRef/c:f", namespaces=NS))
            for ser in g.iter("{%s}ser" % NS["c"])]


def test_export_natif_legende_noms_et_classeur_coherents(tmp_path):
    r, m, col = preparer(tmp_path)
    z = zipfile.ZipFile(io.BytesIO(exporter(r, m)))
    _, graphes = graphes_xml(z)
    g = graphes["COL"]
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]                         # aucune rasterisation
    leg = g.find("c:chart/c:legend", NS)
    assert leg.find("c:legendPos", NS).get("val") == "r"                                         # légende NATIVE à droite
    d = leg.find("c:txPr/a:p/a:pPr/a:defRPr", NS)
    assert d.get("sz") == "1400" and d.get("b") == "1" and d.get("i") == "1" and d.get("u") == "sng"
    assert d.find("a:solidFill/a:srgbClr", NS).get("val") == "CC0000" and d.find("a:latin", NS).get("typeface") == "Arial"
    assert d.find("a:highlight/a:srgbClr", NS).get("val") == "FFFF00"
    # noms : propriété du graphique == cache == classeur embarqué (cellule référencée)
    noms = noms_xml(g)
    assert [n for n, _ in noms] == [NOM, "CAC 40 INDEX"]
    classeurs = [n for n in z.namelist() if n.startswith("ppt/embeddings/")]
    assert classeurs
    bonnes = 0
    for nom, ref in noms:
        feuille, cellule = re.match(r"'?([^'!]+)'?!\$?([A-Z]+)\$?(\d+)", ref).group(1), ref.split("!")[1].replace("$", "")
        for c in classeurs:
            wb = load_workbook(io.BytesIO(z.read(c)))
            if feuille in wb.sheetnames and wb[feuille][cellule].value == nom:
                bonnes += 1
                break
    assert bonnes == 2, noms
    # valeurs intactes
    vals = [[float(v.text) for v in ser.iterfind("c:val/c:numRef/c:numCache/c:pt/c:v", NS)] for ser in g.iter("{%s}ser" % NS["c"])]
    assert vals == [[float(p["y"]) for p in s["cachedPoints"]] for s in col["content"]["series"]]


def test_legende_masquee_et_graphique_historique_inchange(tmp_path):
    r, m, col = preparer(tmp_path, avec_style=False)
    col["style"]["showLegend"] = False
    z = zipfile.ZipFile(io.BytesIO(exporter(r, m)))
    _, graphes = graphes_xml(z)
    assert graphes["COL"].find("c:chart/c:legend", NS) is None                                   # masquée = absente (contenu conservé dans TRAME)
    assert col["style"].get("legendStyle") is None and col["content"]["series"][0]["label"] == NOM
    # historique : sans legendStyle, texte de légende = ancien rendu (fs x 0,9, couleur TEXTE, police du graphique)
    r2, m2, col2 = preparer(tmp_path / "h", avec_style=False) if (tmp_path / "h").mkdir() is None else (None, None, None)
    z2 = zipfile.ZipFile(io.BytesIO(exporter(r2, m2)))
    d = graphes_xml(z2)[1]["COL"].find("c:chart/c:legend/c:txPr/a:p/a:pPr/a:defRPr", NS)
    fs = col2["style"].get("fontSizePt") or 11
    assert d.get("sz") == str(int(round(fs * 0.9 * 100))) and d.get("b") == "0" and d.find("a:solidFill/a:srgbClr", NS).get("val") == "45404F"
    retour = par_nom(reimporter(r2, exporter(r2, m2), tmp_path / "h", "h.pptx"))["COL"]
    assert "legendStyle" not in retour["style"]                                                  # rien d'inventé à l'import


def test_aller_retour_nom_style_modification_powerpoint_reexport(tmp_path):
    r, m, col = preparer(tmp_path)
    pptx = exporter(r, m)
    retour = par_nom(reimporter(r, pptx, tmp_path))["COL"]
    assert retour["style"]["legendStyle"] == {**STYLE}, retour["style"].get("legendStyle")      # styles natifs repris
    assert retour["style"]["legendPosition"] == "right" and not (retour["style"].get("layout") or {}).get("legend")
    assert [s["label"] for s in retour["content"]["series"]] == [NOM, "CAC 40 INDEX"]
    # PowerPoint : nom de la série 2 modifié (cache) et une valeur modifiée ; classeur embarqué conservé
    z = zipfile.ZipFile(io.BytesIO(pptx))
    chart = next(n for n in z.namelist() if re.match(r"ppt/charts/chart\d+\.xml$", n) and NOM.encode("utf-8") in z.read(n))

    def modifier(d):
        t = etree.fromstring(d)
        sers = list(t.iter("{%s}ser" % NS["c"]))
        sers[1].find("c:tx/c:strRef/c:strCache/c:pt/c:v", NS).text = "Nom modifié dans PowerPoint"
        sers[0].find("c:val/c:numRef/c:numCache/c:pt/c:v", NS).text = "99"
        return etree.tostring(t, xml_declaration=True, encoding="UTF-8", standalone=True)

    modif = reecrire(pptx, chart, modifier)
    retour2 = par_nom(reimporter(r, modif, tmp_path, "modif.pptx"))["COL"]
    assert [s["label"] for s in retour2["content"]["series"]] == [NOM, "Nom modifié dans PowerPoint"]
    assert retour2["content"]["series"][0]["cachedPoints"][0]["y"] == 99
    assert retour2["style"]["legendStyle"] == STYLE                                              # propriétés natives conservées
    assert [s["seriesKey"] for s in retour2["content"]["series"]] == [s["seriesKey"] for s in retour["content"]["series"]]


def test_noms_tres_longs_exportes_en_entier_et_legende_native(tmp_path):
    long = "Allocation stratégique long terme multi-actifs internationale " * 3
    long = long.strip()[:150]
    r, m, col = preparer(tmp_path, labels=(long, "W" * 60))
    z = zipfile.ZipFile(io.BytesIO(exporter(r, m)))
    g = graphes_xml(z)[1]["COL"]
    assert [n for n, _ in noms_xml(g)] == [long, "W" * 60]                                       # nom complet, jamais tronqué dans le fichier
    assert g.find("c:chart/c:legend", NS) is not None and not [n for n in z.namelist() if n.startswith("ppt/media/")]


def test_parite_largeurs_legende_js_python_noms_larges():
    """P12-18 : largeur réelle du modèle. Le plancher 0,54 em ne s'applique plus aux légendes horizontales (il forçait des lignes en trop)."""
    lfs = 9.9
    fin, large = "iiiiiiiiii", "WWWWWWWWWW"
    lf, _ = eg._entrees_legende([fin], [8.9], lfs, (None, False, False), 0.0, True)
    lw, _ = eg._entrees_legende([large], [8.9], lfs, (None, False, False), 0.0, True)
    assert abs(lf[0] - 10 * lfs * 0.222) < 1e-6                                                  # i : 0,222 em, plus le plancher 0,54
    assert abs(lw[0] - 10 * lfs * 0.944) < 1e-6                                                  # W : 0,944 em
    assert lw[0] > 10 * lfs * 0.54
    capee, _ = eg._entrees_legende([large * 5], [8.9], lfs, (None, False, False), 60.0, True)
    assert capee[0] == 60.0                                                                      # plafond d'affichage
    vert, _ = eg._entrees_legende([fin], [8.9], lfs, (None, False, False), 0.0, False)
    assert abs(vert[0] - 10 * lfs * 0.54) < 1e-9                                                 # verticale : plancher historique conservé


def test_d2_python_police_effective_heritee():
    """D2 : sans police de légende, la mesure Python utilise la police du graphique (monospace plus large que Arial pour des caractères étroits)."""
    _, look_h, _ = eg.legende_style({"fontFamily": "Courier New"}, 11)
    _, look_p, _ = eg.legende_style({"fontFamily": "Courier New", "legendStyle": {"fontFamily": "Arial"}}, 11)
    _, look_0, _ = eg.legende_style({}, 11)
    assert look_h[0] == "Courier New" and look_p[0] == "Arial" and look_0[0] is None
    etroit = "i" * 30
    mono, _ = eg._entrees_legende([etroit], [8.9], 9.9, look_h, 0.0)
    arial, _ = eg._entrees_legende([etroit], [8.9], 9.9, look_p, 0.0)
    assert mono[0] > arial[0]


def _noms_classeur(z, g):
    """Valeurs des cellules de noms référencées par le graphique, lues dans le classeur embarqué."""
    out = []
    for c in [n for n in z.namelist() if n.startswith("ppt/embeddings/")]:
        wb = load_workbook(io.BytesIO(z.read(c)))
        out.append(wb)
    res = []
    for nom, ref in noms_xml(g):
        feuille, cellule = re.match(r"'?([^'!]+)'?!\$?([A-Z]+)\$?(\d+)", ref).group(1), ref.split("!")[1].replace("$", "")
        res.append(next((wb[feuille][cellule].value for wb in out if feuille in wb.sheetnames and wb[feuille][cellule].value == nom), None))
    return res


def test_fichiers_pptx_representatifs_coherence_modele_xml_cache_classeur(tmp_path):
    """Génère les PPTX représentatifs (joints au ZIP) : 4 positions, légende masquée, police personnalisée, grande légende, noms longs, noms
    identiques, part de camembert renommée. Pour chacun : légende native, noms identiques dans le modèle, le graphique, le cache XML et le classeur
    embarqué, valeurs intactes, aucune image."""
    import os
    sortie = os.path.join(os.environ.get("TRAME_P6_AUDIT_DIR", str(tmp_path)), "pptx")
    os.makedirs(sortie, exist_ok=True)
    long = ("Allocation stratégique long terme multi-actifs internationale " * 3).strip()[:150]
    cas = {"position_top": dict(legendPosition="top"), "position_bottom": dict(legendPosition="bottom"), "position_left": dict(legendPosition="left"),
           "position_right": dict(legendPosition="right"), "legende_masquee": dict(showLegend=False),
           "police_personnalisee": dict(legendStyle={"fontFamily": "Courier New", "fontSizePt": 14, "bold": True, "color": "#CC0000"}),
           "grande_legende": dict(legendStyle={"fontSizePt": 40}), "noms_longs": dict(_labels=(long, "W" * 60)),
           "noms_identiques": dict(_labels=("MSCI WORLD", "MSCI WORLD"))}
    for nom, extra in cas.items():
        labels = extra.pop("_labels", ("Fonds A", "Fonds B"))
        r, m, col = preparer(tmp_path / nom, labels=labels) if (tmp_path / nom).mkdir() is None else (None, None, None)
        col["style"].update(extra)
        col["style"].setdefault("showLegend", True)
        pptx = exporter(r, m)
        (open(os.path.join(sortie, f"{nom}.pptx"), "wb")).write(pptx)
        z = zipfile.ZipFile(io.BytesIO(pptx))
        g = graphes_xml(z)[1]["COL"]
        assert not [n for n in z.namelist() if n.startswith("ppt/media/")], nom
        assert (g.find("c:chart/c:legend", NS) is not None) == (col["style"]["showLegend"] is not False), nom
        modele_noms = [s["label"] for s in col["content"]["series"]]
        assert [n for n, _ in noms_xml(g)] == modele_noms == _noms_classeur(z, g), nom                   # modèle == XML (cache) == classeur embarqué
        vals = [[float(v.text) for v in ser.iterfind("c:val/c:numRef/c:numCache/c:pt/c:v", NS)] for ser in g.iter("{%s}ser" % NS["c"])]
        assert vals == [[float(p["y"]) for p in s["cachedPoints"]] for s in col["content"]["series"]], nom
        if "legendPosition" in extra:
            assert g.find("c:chart/c:legend/c:legendPos", NS).get("val") == {"top": "t", "bottom": "b", "left": "l", "right": "r"}[extra["legendPosition"]]
    # part de camembert renommée : catégorie du graphique, cache et classeur
    r, m = modele(tmp_path / "cam") if (tmp_path / "cam").mkdir() is None else (None, None)
    cam = par_nom(m)["CAM"]
    cam["content"]["slices"][1]["label"] = "Obligations souveraines"
    cam["style"].update(showLegend=True, legendPosition="right")
    pptx = exporter(r, m)
    open(os.path.join(sortie, "part_renommee.pptx"), "wb").write(pptx)
    z = zipfile.ZipFile(io.BytesIO(pptx))
    g = graphes_xml(z)[1]["CAM"]
    cats = [v.text for v in g.iterfind(".//c:cat//c:strCache/c:pt/c:v", NS)]
    assert cats == [p["label"] for p in cam["content"]["slices"]] and "Obligations souveraines" in cats
    assert any(v.value == "Obligations souveraines" for c in [n for n in z.namelist() if n.startswith("ppt/embeddings/")]
               for ws in load_workbook(io.BytesIO(z.read(c))).worksheets for row in ws.iter_rows() for v in row)


def test_d1_diagnostic_export_grande_legende():
    """D1 / PPTX : la légende native reste complète dans le fichier (rien n'est supprimé) ; quand TRAME n'en dessine pas toutes les entrées
    (données prioritaires), l'export le signale par le diagnostic existant (plan.signaler)."""
    class P:
        def __init__(self): self.vu = []
        def signaler(self, niveau, code, message, sid, eid): self.vu.append((niveau, code))
    pts = [{"x": f"T{i}", "y": float(i)} for i in range(4)]
    contenu = {"chartType": "column", "series": [{"seriesKey": "s1", "label": "Fonds A", "cachedPoints": pts}, {"seriesKey": "s2", "label": "Fonds B", "cachedPoints": pts}]}
    def run(st, W, H):
        p = P(); eg._signaler_legende(p, "s", {"name": "G", "elementId": "e"}, dict({"showLegend": True, "legendPosition": "bottom", "fontSizePt": 11}, **st), contenu, 11, W, H); return p.vu
    # arbitrage du 18/11 (sécurité d'export) : ce cas compromet la visibilité des données dans PowerPoint → avertissement + BLOCAGE
    assert run({"legendStyle": {"fontSizePt": 40}}, 240, 160) == [("avertissement", "legende-trop-grande"), ("bloquant", "legende-donnees-illisibles")]
    assert run({"legendStyle": {"fontSizePt": 30}}, 120, 100) != []
    assert run({}, 240, 160) == [] and run({"legendStyle": {"fontSizePt": 9}}, 480, 270) == []
