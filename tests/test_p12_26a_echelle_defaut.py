"""P12-26A — le défaut d'un graphique neuf est timeScale « index » (une bande par observation).

Le moteur d'axes n'est pas rejoué ici. Un nuage remplace l'axe X par un axe numérique, sans cette clé.
"""
import json
import subprocess
from pathlib import Path

import playwright
import sys

RACINE = Path(__file__).resolve().parents[1]
NODE = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")


def test_defaut_index_et_nuage_numerique(tmp_path):
    script = tmp_path / "p26a.js"
    script.write_text(
        "global.window = global; global.DeckMaker = {};\n"
        f"require({json.dumps(str(RACINE / 'static/js/atelier/contrats.js'))});\n"
        f"require({json.dumps(str(RACINE / 'static/js/atelier/element-ops.js'))});\n"
        "const U = DeckMaker.utils, O = DeckMaker.workspace.ops07;\n"
        "const e = U.createElement('chart');\n"
        "const nuage = U.createElement('chart');\n"
        "O.newChart(nuage, 'scatter');\n"
        "const combi = U.createElement('chart');\n"
        "O.newChart(combi, 'combo');\n"
        "console.log(JSON.stringify({\n"
        "  ligne: e.style.axisX.timeScale,\n"
        "  y: e.style.axisY.format.kind,\n"
        "  nuage: nuage.style.axisX,\n"
        "  combiX: combi.style.axisX.timeScale,\n"
        "  combiY2: !!combi.style.axisY2\n"
        "}));\n", encoding="utf-8")
    brut = subprocess.run([str(NODE), str(script)], capture_output=True, text=True)
    assert brut.returncode == 0, brut.stderr
    out = json.loads(brut.stdout)
    assert out["ligne"] == "index" and out["y"] == "number"
    assert out["nuage"]["format"]["kind"] == "number" and "timeScale" not in out["nuage"]
    assert out["combiX"] == "index" and out["combiY2"] is True
