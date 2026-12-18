"""P10-06 — titres et descriptions des graphiques : contrat (parité JS/Python), export PowerPoint natif (c:userShapes),
anciens graphiques inchangés. Données synthétiques ; aucun dossier data/ réel."""
import copy
import json
import subprocess
import zipfile
import io
from pathlib import Path

from lxml import etree

from trame import conversion, projets
from test_p10_01_composants_graphiques import (NODE, NS, RACINE, reglages, source, par_nom, exporter, graphes_xml)

DESC = {"show": True, "text": "Source : données synthétiques", "position": "bottom",
        "style": {"fontSizePt": 10, "italic": True, "color": "#445566", "align": "right"}}
TSTYLE = {"fontFamily": "Arial", "fontSizePt": 20, "bold": True, "italic": True, "underline": True, "color": "#112233",
          "highlightColor": "#FFFF00", "align": "center"}
CDR = "http://schemas.openxmlformats.org/drawingml/2006/chartDrawing"


def test_p10_06_parite_contrat_js_python(tmp_path):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    base = par_nom(m)["COL"]
    cas = []

    def aj(nom, mut, attendu):
        el = copy.deepcopy(base)
        mut(el["style"])
        cas.append({"nom": nom, "el": el, "attendu": attendu})

    aj("rien", lambda s: None, True)
    aj("tout valide", lambda s: s.update(titleStyle=dict(TSTYLE), titlePosition="left", description=copy.deepcopy(DESC),
                                         layout={"description": {"x": .1, "y": .8, "w": .5, "h": .1}}), True)
    aj("bordure interdite", lambda s: s.update(titleStyle={"border": "1px"}), False)
    aj("taille nulle", lambda s: s.update(titleStyle={"fontSizePt": 0}), False)
    aj("couleur invalide", lambda s: s.update(titleStyle={"color": "rouge"}), False)
    aj("position titre inconnue", lambda s: s.update(titlePosition="centre"), False)
    aj("position description inconnue", lambda s: s.update(description=dict(DESC, position="diag")), False)
    aj("description > 500", lambda s: s.update(description=dict(DESC, text="x" * 501)), False)
    aj("clé de description inconnue", lambda s: s.update(description=dict(DESC, inconnue=1)), False)
    aj("description non objet", lambda s: s.update(description="texte"), False)
    aj("layout.description sans w", lambda s: s.update(layout={"description": {"x": .1, "y": .1, "h": .1}}), False)

    def statut_python(el):
        p = copy.deepcopy(m)
        p["slides"][0]["elements"] = [el]
        return not [e for e in projets.erreurs(p) if "style" in e]

    f = tmp_path / "cas.json"
    f.write_text(json.dumps([{**c, "projet": dict(m, slides=[dict(m["slides"][0], elements=[c["el"]])])} for c in cas]), encoding="utf-8")
    js = tmp_path / "parite.js"
    js.write_text("global.window = global; global.DeckMaker = {};\n"
                  f"require({json.dumps(str(RACINE / 'static/js/atelier/contrats.js'))});\n"
                  "const cas = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
                  "console.log(JSON.stringify(cas.map(c => { const v = DeckMaker.utils.validateProject(c.projet);"
                  " return v.ok || !v.errors.some(e => e.indexOf('style') !== -1); })));\n", encoding="utf-8")
    sortie = subprocess.run([str(NODE), str(js), str(f)], capture_output=True, text=True, check=True).stdout
    for c, ok_js in zip(cas, json.loads(sortie)):
        assert statut_python(c["el"]) == c["attendu"], ("Python", c["nom"])
        assert ok_js == c["attendu"], ("JS", c["nom"])


def test_p10_06_export_natif_description_et_ancien_inchange(tmp_path):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    els = par_nom(m)
    ancien = copy.deepcopy(els["LIG"])
    els["COL"]["style"].update(title="Mon titre", showTitle=True, titleStyle=dict(TSTYLE), description=copy.deepcopy(DESC))
    els["BAR"]["style"].update(title="Titre masqué", showTitle=False, description={"show": False, "text": "caché"})
    contenu = exporter(r, m)
    z = zipfile.ZipFile(io.BytesIO(contenu))
    _, graphes = graphes_xml(z)
    # COL : titre natif stylé + description en zone de texte native (userShapes)
    col = graphes["COL"]
    rpr = col.find("c:chart/c:title//a:rPr", NS)
    assert rpr is not None and rpr.get("b") == "1" and rpr.get("i") == "1" and rpr.get("u") == "sng" and rpr.get("sz") == "2000"
    us = col.find("c:userShapes", NS)
    assert us is not None
    rels = [n for n in z.namelist() if n.startswith("ppt/charts/_rels/")]
    drawings = [n for n in z.namelist() if n.startswith("ppt/drawings/drawing")]
    assert drawings, z.namelist()
    d = etree.fromstring(z.read(drawings[0]))
    textes = "".join(d.itertext())
    assert "Source : données synthétiques" in textes
    assert d.find(".//{%s}relSizeAnchor" % CDR) is not None
    ct = z.read("[Content_Types].xml").decode()
    assert "drawingml.chartshapes+xml" in ct
    # graphiques natifs, classeur intégré, séries intactes ; aucune image ajoutée
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]
    assert [n for n in z.namelist() if n.startswith("ppt/embeddings/")]
    assert len(list(col.iter("{%s}ser" % NS["c"]))) == 2
    # BAR : description masquée → aucune userShapes ; titre masqué → c:autoTitleDeleted
    bar = graphes["BAR"]
    assert bar.find("c:userShapes", NS) is None and "caché" not in etree.tostring(bar, encoding="unicode")
    # ancien graphique non touché : pas de description, pas de userShapes
    assert graphes["LIG"].find("c:userShapes", NS) is None
    assert ancien["style"] == par_nom(m)["LIG"]["style"]
