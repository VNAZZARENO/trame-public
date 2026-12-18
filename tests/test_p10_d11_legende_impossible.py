"""D11 — légende impossible à contenir dans le graphique. Oracle indépendant : la hauteur / largeur nécessaires sont
recalculées ici à partir de la géométrie des entrées (rangées de 1,5 × taille, colonne de 1,6 × taille), sans réutiliser
fitLegendRect ni legende_ajustee. Une parité JS/Python seule ne prouverait rien : les deux partageaient le même défaut."""
import json
import subprocess
from pathlib import Path

import playwright

from trame import export_graphiques as EG
import sys

RACINE = Path(__file__).resolve().parents[1]
NODE = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")


def oracle(noms, fs, position):
    """(largeur mini, hauteur) d'après la géométrie des entrées ; derniere ligne de base = haut + hauteur - 0,4·lfs."""
    lfs = fs * 0.9
    larg = [len(n) * lfs * 0.54 for n in noms]
    if position in ("left", "right"):
        return max(larg) + lfs * 0.9 + 8, len(noms) * lfs * 1.6 + lfs * 0.4
    return max(larg) + lfs * 0.9 + 4 + 12, None


CAS = [  # nom, noms, police, position, W, H, tient ?
    ("reproduit contre-audit 12 parts 18 pt gauche", [f"Part {i}" for i in range(12)], 18, "left", 240, 200, False),
    ("tient normalement", ["Fonds A", "Fonds B"], 11, "bottom", 320, 216, True),
    ("hauteur exacte", ["A", "B", "C"], 10, "right", 200, 3 * 10 * 0.9 * 1.6 + 10 * 0.9 * 0.4, True),
    ("dépasse la hauteur", [f"S{i}" for i in range(20)], 11, "left", 320, 216, False),
    ("dépasse la largeur", ["Un nom de série absurdement long pour un si petit graphique"], 11, "bottom", 120, 216, False),
    ("noms très longs, verticale", ["x" * 80, "y" * 80], 11, "right", 200, 300, False),
    ("haut", ["A", "B"], 11, "top", 320, 216, True),
    ("une seule série", ["Seule"], 11, "bottom", 320, 216, True),
    ("sans série", [], 11, "bottom", 320, 216, True),
]


def test_d11_python_detecte_l_impossibilite():
    for nom, noms, fs, pos, W, H, tient in CAS:
        w, h, ok = EG.legende_besoin(noms, None, fs, pos, W, H)
        if noms:
            ow, oh = oracle(noms, fs, pos)
            assert abs(w - ow) < 1e-6 or pos in ("top", "bottom"), (nom, w, ow)
            if oh is not None:
                assert abs(h - oh) < 1e-6, (nom, h, oh)
        assert ok == tient, (nom, w, h, W, H)
        assert EG.legende_besoin(noms, None, fs, pos, W, H)[2] == ok


def test_d11_js_detecte_et_parite(tmp_path):
    script = tmp_path / "d11.js"
    script.write_text(
        "global.window = global; global.DeckMaker = {};\n"
        f"require({json.dumps(str(RACINE / 'static/js/atelier/contrats.js'))}); require({json.dumps(str(RACINE / 'static/js/atelier/chart-render.js'))});\n"
        "const Ch = DeckMaker.workspace.charts, cas = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
        "console.log(JSON.stringify(cas.map(c => Ch.fitLegendRect(c[1].map(n => ({name: n, swatch: 'rect'})), c[2], c[3], {x: 0, y: 0, w: c[4], h: 0}, c[4], c[5]))));\n", encoding="utf-8")
    (tmp_path / "cas.json").write_text(json.dumps(CAS), encoding="utf-8")
    js = json.loads(subprocess.run([str(NODE), str(script), str(tmp_path / "cas.json")], capture_output=True, text=True, check=True).stdout)
    for (nom, noms, fs, pos, W, H, tient), r in zip(CAS, js):
        assert r["fits"] == tient, (nom, r)                                   # impossibilité détectée explicitement
        w, h, ok = EG.legende_besoin(noms, None, fs, pos, W, H)
        assert ok == r["fits"] and abs(r["needH"] - h) < 1e-6, (nom, r, h)    # parité
        if tient:   # le cadre contient réellement toutes les entrées (oracle)
            _, oh = oracle(noms, fs, pos) if noms else (0, 0)
            assert r["h"] + 1e-6 >= (oh or 0) and r["x"] + r["w"] <= W + 1e-6 and r["y"] + r["h"] <= H + 1e-6, (nom, r)
        else:       # jamais présenté comme conforme : le besoin dépasse le graphique
            assert r["needH"] > H or r["needW"] > W, (nom, r)
    reproduit = js[0]
    assert abs(reproduit["needH"] - 317.52) < 0.01 and reproduit["h"] == 200 and not reproduit["fits"]


def test_d11_export_avertit_sans_modifier(tmp_path):
    """Export natif conservé (aucune entrée retirée, police inchangée) mais jamais présenté comme conforme."""
    class P:
        def __init__(self): self.vu = []
        def signaler(self, niveau, code, message, sid, eid): self.vu.append((niveau, code))
    el = {"name": "G", "elementId": "e1"}
    contenu = {"chartType": "doughnut", "slices": [{"sliceKey": f"p{i}", "label": f"Part {i}", "value": 1} for i in range(12)]}
    st = {"showLegend": True, "legendPosition": "left", "fontSizePt": 18}
    p = P(); EG._signaler_legende(p, "s", el, st, contenu, 18, 240, 200)
    assert p.vu == [("avertissement", "legende-incomplete")]
    p = P(); EG._signaler_legende(p, "s", el, st, contenu, 11, 640, 480)   # tient : aucun avertissement
    assert p.vu == []
