"""D12 / D13 — légendes automatiques non contrôlées et faux diagnostic des légendes horizontales.
Oracle indépendant : positions réelles des entrées recalculées ici (rangées de 1,5·lfs, colonne de 1,6·lfs, largeur des
entrées = pastille + 4 + texte + 12), sans réutiliser fitLegendRect, legende_besoin ni legende_ajustee."""
import json
import subprocess
from pathlib import Path

import playwright

from trame import export_graphiques as EG
import sys

RACINE = Path(__file__).resolve().parents[1]
NODE = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
NOMS12 = [f"Part {i}" for i in range(12)]


def oracle_haut(noms, fs, largeur):
    """Hauteur d'une légende horizontale (P12-18) : largeur réelle des noms, écart de 12 pt entre les entrées seulement."""
    lfs = fs * 0.9
    items = [lfs * 0.9 + 4 + EG.largeur_texte(n, lfs) for n in noms]
    rangs, rw = 1, 0.0
    for w in items:
        ajout = w if rw == 0 else 12.0 + w
        if rw + ajout > largeur and rw > 0:
            rangs, rw, ajout = rangs + 1, 0.0, w
        rw += ajout
    return rangs * lfs * 1.5, (max(items) if items else 0.0)


def js(tmp_path, appels):
    script = tmp_path / "d12.js"
    script.write_text(
        "global.window = global; global.DeckMaker = {};\n"
        f"require({json.dumps(str(RACINE / 'static/js/atelier/contrats.js'))}); require({json.dumps(str(RACINE / 'static/js/atelier/chart-render.js'))});\n"
        "const Ch = DeckMaker.workspace.charts, a = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
        "console.log(JSON.stringify(a.map(c => Ch.fitLegendRect(c.noms.map(n => ({name: n, swatch: 'rect'})), c.fs, c.pos, c.r, c.W, c.H))));\n", encoding="utf-8")
    (tmp_path / "a.json").write_text(json.dumps(appels), encoding="utf-8")
    return json.loads(subprocess.run([str(NODE), str(script), str(tmp_path / "a.json")], capture_output=True, text=True, check=True).stdout)


def test_d13_cas_du_contre_audit_largeur_minimale_et_disponible(tmp_path):
    h_min, entree = oracle_haut(NOMS12, 18, 0)          # largeur minimale (une entrée par rangée)
    h_240, _ = oracle_haut(NOMS12, 18, 240)
    assert abs(h_min - 291.60) < 0.01                                            # une entrée par rangée : hauteur inchangée
    assert h_240 < 145.80 - 1                                                    # P12-18 : plus compacte que le plancher 0,54 em (145,8 pt)
    w, h, ok = EG.legende_besoin(NOMS12, None, 18, "bottom", 240, 200)           # faisabilité maximale
    assert ok and abs(h - h_240) < 0.01 and h <= 200                             # Python : plus de faux diagnostic
    w, h, ok = EG.legende_besoin(NOMS12, None, 18, "bottom", 240, 200, 10)       # cadre étroit demandé : largeur utilisée = entrée la plus large
    assert abs(w - entree) < 1e-6 and not ok and abs(h - 291.60) < 0.01
    r = js(tmp_path, [{"noms": NOMS12, "fs": 18, "pos": "bottom", "r": {"x": 0, "y": 0, "w": 10, "h": 0}, "W": 240, "H": 200},
                      {"noms": NOMS12, "fs": 18, "pos": "bottom", "r": {"x": 0, "y": 0, "w": 240, "h": 0}, "W": 240, "H": 200}])
    assert r[0]["canFit"] is True and r[0]["fits"] is False          # étroite : ne tient pas MAINTENANT, mais faisable
    assert r[1]["canFit"] is True and r[1]["fits"] is True            # élargie : valide
    assert r[1]["deficit"] == 0 and r[0]["deficit"] > r[1]["deficit"]  # un geste d'élargissement réduit le manque
    # oracle des positions effectives : la dernière ligne de base reste dans le graphique quand la légende est élargie
    assert 0 + h_240 <= 200


def test_d13_verticale_reste_impossible_et_horizontale_impossible(tmp_path):
    r = js(tmp_path, [{"noms": NOMS12, "fs": 18, "pos": "left", "r": {"x": 0, "y": 0, "w": 240, "h": 0}, "W": 240, "H": 200},
                      {"noms": [f"x{i}" * 40 for i in range(3)], "fs": 11, "pos": "top", "r": {"x": 0, "y": 0, "w": 0, "h": 0}, "W": 120, "H": 200},
                      {"noms": ["Seule"], "fs": 11, "pos": "right", "r": {"x": 0, "y": 0, "w": 0, "h": 0}, "W": 320, "H": 216},
                      {"noms": [], "fs": 11, "pos": "bottom", "r": {"x": 0, "y": 0, "w": 0, "h": 0}, "W": 320, "H": 216}])
    assert r[0]["canFit"] is False and r[0]["fits"] is False and abs(r[0]["needH"] - 317.52) < 0.01
    assert r[1]["canFit"] is False                                    # un nom plus large que le graphique : impossible
    assert r[2]["canFit"] and r[2]["fits"] and r[3]["canFit"] and r[3]["fits"]
    assert EG.legende_besoin(NOMS12, None, 18, "left", 240, 200)[2] is False


def test_d12_export_avertit_pour_auto_et_manuel_sans_faux_avertissement():
    class P:
        def __init__(self): self.vu = []
        def signaler(self, niveau, code, message, sid, eid): self.vu.append(code)
    el = {"name": "G", "elementId": "e1"}
    contenu = {"chartType": "doughnut", "slices": [{"sliceKey": f"p{i}", "label": n, "value": 1} for i, n in enumerate(NOMS12)]}
    def run(st, fs=18, W=240, H=200, ct=contenu):
        p = P(); EG._signaler_legende(p, "s", el, dict({"showLegend": True, "fontSizePt": fs}, **st), ct, fs, W, H); return p.vu
    assert run({"legendPosition": "left"}) == ["legende-incomplete"]                                    # automatique débordante
    assert run({"legendPosition": "left", "layout": {"legend": {"x": 0.0, "y": 0.0, "w": 0.4, "h": 0.5}}}) == ["legende-incomplete"]   # manuelle débordante
    assert run({"legendPosition": "bottom"}) == ["legende-trop-grande"]                                 # horizontale auto : tient (145,8 pt) mais > 30 % de H : P10-07 D1 (entrées non dessinées dans TRAME, PPTX complet)
    assert run({"legendPosition": "bottom", "layout": {"legend": {"x": 0.0, "y": 0.5, "w": 1.0, "h": 0.5}}}) == []   # manuelle élargie : valide
    assert run({"legendPosition": "bottom", "layout": {"legend": {"x": 0.0, "y": 0.5, "w": 0.05, "h": 0.2}}}) == ["legende-incomplete"]  # manuelle étroite
    assert run({"legendPosition": "left"}, fs=8, W=640, H=480) == []                                    # valide


def test_d14_python_position_reelle_et_arrondi():
    """D14 : légende AUTOMATIQUE décalée par le titre = `legende-decalee` (jamais « incomplète » : PowerPoint la ramène dans le
    graphique, mesuré) ; sans titre, contenue : aucun avertissement. Cas du contre-audit : 240 × 200 pt, 7 parts, 18 pt, gauche."""
    class P:
        def __init__(self): self.vu = []
        def signaler(self, niveau, code, message, sid, eid): self.vu.append(code)
    el = {"name": "G", "elementId": "e1"}
    contenu = {"chartType": "doughnut", "slices": [{"sliceKey": f"p{i}", "label": f"Part {i}", "value": 1} for i in range(7)]}
    def run(pos, titre, W=240, H=200, ct=contenu, **plus):
        st = dict({"showLegend": True, "fontSizePt": 18, "legendPosition": pos, "title": titre, "showTitle": bool(titre)}, **plus)
        p = P(); EG._signaler_legende(p, "s", el, st, ct, 18, W, H); return p.vu
    assert run("left", None) == []                              # sans titre : contenue (bas du texte 185 pt)
    # P10-07 D1 : avec titre, la légende automatique n'est plus dessinée hors du graphique dans TRAME : l'entrée qui ne tient pas n'est pas
    # dessinée (données prioritaires) → diagnostic « trop grande » (le PPTX garde la légende native complète), plus « décalée ».
    assert run("left", "Titre") == ["legende-trop-grande"]
    assert run("right", "Titre") == ["legende-trop-grande"]
    manuelle = {"layout": {"legend": {"x": 0.0, "y": 0.2, "w": 0.4, "h": 0.8}}}
    assert run("left", "Titre", **manuelle) == []               # manuelle valide (bornée au graphique) : aucun
    assert EG.legende_hors_cadre([0, 0, 50, 200 + 0.7 * 16.2 + 0.4], False, 16.2, 240, 200) is False   # arrondi toléré
    assert EG.legende_hors_cadre([0, 0, 50, 200 + 0.7 * 16.2 + 0.6], False, 16.2, 240, 200) is True
    assert EG.legende_hors_cadre([-1, 0, 50, 100], True, 16.2, 240, 200) is True                      # bord gauche
    assert EG.legende_hors_cadre([200, 0, 50, 100], True, 16.2, 240, 200) is True                      # bord droit
