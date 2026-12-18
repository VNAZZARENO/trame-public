"""P12-18 — disposition compacte des légendes horizontales et alignement gauche / centre / droite.

La largeur vient du modèle de caractères (même fonction que le Workspace sans canvas). L'écart de 12 pt ne compte
qu'entre deux entrées. Une légende verticale garde sa colonne. PowerPoint reçoit un graphique natif : le cadre de la
légende est décalé, aucune forme n'imite les lignes.
"""
import io
import json
import subprocess
import zipfile
from pathlib import Path

import playwright

from trame import export_graphiques as EG
from test_p10_01_composants_graphiques import NS, exporter, graphes_xml
from test_p10_06_d4_reimport import modele
import sys

RACINE = Path(__file__).resolve().parents[1]
NODE = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
NOMS = ["A", "BB", "Sycomore Allocation Patrimoine", "C"]


def test_lignes_minimales_et_alignement_du_bloc():
    lfs = 11 * 0.9
    une = lfs * 1.5
    h = EG.legende_besoin(NOMS, None, 11, "bottom", 480, 300)[1]
    assert h <= une * 2 + 1e-6 and h < len(NOMS) * une
    ancien, rangs = 0.0, 1
    for w in [len(n) * lfs * 0.54 + lfs * 0.9 + 4 + 12 for n in NOMS]:
        if ancien + w > 480 and ancien:
            rangs, ancien = rangs + 1, 0.0
        ancien += w
    assert h <= rangs * une + 1e-6

    def cadre(align):
        st = {"showLegend": True, "legendPosition": "bottom", "fontSizePt": 11}
        if align:
            st["legendStyle"] = {"align": align}
        return EG.geometrie(st, NOMS, 480, 300)[1]

    gauche, centre, droite, absent = cadre("left"), cadre("center"), cadre("right"), cadre(None)
    assert gauche[0] == absent[0] and gauche[2] == centre[2] == droite[2]
    assert centre[0] > gauche[0] and droite[0] > centre[0]
    assert abs((gauche[0] + droite[0]) / 2 - centre[0]) < 1e-6
    st = {"showLegend": True, "legendPosition": "left", "fontSizePt": 11, "legendStyle": {"align": "right"}}
    verticale = EG.geometrie(st, NOMS, 480, 300)[1]
    st["legendStyle"] = {"align": "center"}
    assert EG.geometrie(st, NOMS, 480, 300)[1] == verticale


def test_pptx_natif_decale_le_cadre_sans_objet_artificiel(tmp_path):
    r, m = modele(tmp_path)
    col = next(e for s in m["slides"] for e in s["elements"] if e.get("kind") == "chart")
    col["style"].update(showLegend=True, legendPosition="bottom", fontSizePt=11)
    col["style"].pop("layout", None)
    for s, lab in zip(col["content"]["series"], ("Fonds A", "Fonds B")):
        s["label"] = lab
    avant = [[p["y"] for p in s["cachedPoints"]] for s in col["content"]["series"]]
    col["style"]["legendStyle"] = {"align": "center"}
    z = zipfile.ZipFile(io.BytesIO(exporter(r, m)))
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]
    g = graphes_xml(z)[1][col["name"]]
    leg = g.find("c:chart/c:legend", NS)
    assert leg is not None and leg.find("c:layout/c:manualLayout/c:x", NS) is not None
    assert leg.find("c:txPr//a:pPr", NS).get("algn") is None
    assert g.find("c:userShapes", NS) is None
    assert float(leg.find("c:layout/c:manualLayout/c:x", NS).get("val")) > 0.02
    vals = [[float(v.text) for v in ser.iterfind("c:val/c:numRef/c:numCache/c:pt/c:v", NS)] for ser in g.iter("{%s}ser" % NS["c"])]
    assert vals == avant


def test_parite_js_et_rejet_du_justifie(tmp_path):
    cas = [{"noms": NOMS, "fs": 11, "pos": "bottom", "W": 480, "H": 300},
           {"noms": [f"Part {i}" for i in range(12)], "fs": 18, "pos": "left", "W": 240, "H": 200}]
    script = tmp_path / "p12_18.js"
    script.write_text(
        "global.window = global; global.DeckMaker = {};\n"
        f"require({json.dumps(str(RACINE / 'static/js/atelier/contrats.js'))});\n"
        f"require({json.dumps(str(RACINE / 'static/js/atelier/chart-parts.js'))});\n"
        f"require({json.dumps(str(RACINE / 'static/js/atelier/chart-render.js'))});\n"
        "const U = DeckMaker.utils, CP = DeckMaker.workspace.chartParts, Ch = DeckMaker.workspace.charts;\n"
        "const cas = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
        "const e = U.createElement('chart');\n"
        "const centre = CP.setLegendStyle(e, 'align', 'center');\n"
        "const justifie = CP.setLegendStyle(e, 'align', 'justify');\n"
        "const retire = CP.setLegendStyle({ kind: 'chart', style: centre.value }, 'align', null);\n"
        "console.log(JSON.stringify({\n"
        "  neuf: e.style.legendStyle || null,\n"
        "  centre: centre.ok && centre.value.legendStyle.align,\n"
        "  justifie: justifie.ok ? 'accepté' : justifie.message,\n"
        "  retire: retire.ok && !retire.value.legendStyle,\n"
        "  hauteurs: cas.map(c => Ch.fitLegendRect(c.noms.map(n => ({ name: n, swatch: 'rect' })), c.fs, c.pos, { x: 0, y: 0, w: c.W, h: 0 }, c.W, c.H).needH)\n"
        "}));\n", encoding="utf-8")
    (tmp_path / "cas.json").write_text(json.dumps(cas), encoding="utf-8")
    brut = subprocess.run([str(NODE), str(script), str(tmp_path / "cas.json")], capture_output=True, text=True)
    assert brut.returncode == 0, brut.stderr
    out = json.loads(brut.stdout)
    assert out["neuf"] is None
    assert out["centre"] == "center" and out["retire"] is True and "right" in out["justifie"]
    for c, h in zip(cas, out["hauteurs"]):
        assert abs(h - EG.legende_besoin(c["noms"], None, c["fs"], c["pos"], c["W"], c["H"])[1]) < 1e-6
    assert abs(out["hauteurs"][1] - 317.52) < 0.01
