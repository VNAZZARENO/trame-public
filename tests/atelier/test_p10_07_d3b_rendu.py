"""P10-07 D3-B — rendu réel dans Chromium du style RÉELLEMENT IMPORTÉ (thème Calibri, police générale du graphique Arial, légende / titre /
description héritant d'Arial) : la police calculée (getComputedStyle) des textes est Arial, pas la police du thème. Données synthétiques."""
import importlib.util
import json
import os
import sys
from pathlib import Path

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture

POLICES = """() => { const s = document.querySelector('.dm-workspace-slide [data-dm-element-id="ga"] svg');
  const f = sel => { const t = s.querySelector(sel); return t ? getComputedStyle(t).fontFamily : null; };
  return { legende: f('[data-legend-key]'), titre: f('[data-chart-part="title"] text'), description: f('[data-chart-part="description"] text') }; }"""


def styles_importes(tmp_path):
    """Exécute le VRAI parcours export → ajustement du thème → import Python (tests/test_p10_07_d3b_police_generale.py) ; les modules de tests/
    sont chargés par leur chemin (tests/atelier contient un homonyme de test_p10_01_composants_graphiques)."""
    racine = Path(__file__).resolve().parents[1]
    sauve = {k: sys.modules.pop(k) for k in ("test_p10_01_composants_graphiques",) if k in sys.modules}
    sys.path.insert(0, str(racine))
    try:
        spec = importlib.util.spec_from_file_location("d3b_python", racine / "test_p10_07_d3b_police_generale.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out = {}
        for partie in ("legende", "titre", "description"):
            d = tmp_path / partie
            d.mkdir()
            r, pptx = mod.produire(d, "Arial", None, "Calibri", partie)
            st = mod.par_nom(mod.reimporter(r, pptx, d))["COL"]["style"]
            out[partie] = {k: st.get(k) for k in ("fontFamily", "legendStyle", "titleStyle", "description")}
        return out
    finally:
        sys.path.remove(str(racine))
        sys.modules.pop("test_p10_01_composants_graphiques", None)
        sys.modules.update(sauve)


def test_d3b_rendu_svg_du_style_importe(app, tmp_path):  # noqa: F811
    styles = styles_importes(tmp_path)
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.5, h=.6)])
    resultats = {}
    for partie, st in styles.items():
        js = " ".join(f"e.style.{k} = {json.dumps(v)};" if v is not None else f"delete e.style.{k};" for k, v in st.items())
        modifier_el(page, pid, 'ga', js + " e.style.showLegend = true; e.style.legendPosition = 'bottom'; e.style.title = 'Titre'; e.style.showTitle = true;")
        assert element(page, pid, 'ga')['style']['fontFamily'] == 'Arial'
        polices = page.evaluate(POLICES)
        resultats[partie] = {'style_importe': st, 'polices_calculees': polices}
        capture(page, f'P10-07-D3B-rendu-{partie}')
        premiere = lambda v: (v or '').split(',')[0].strip('"\' ')
        assert premiere(polices[partie]) == 'Arial', (partie, polices)                         # composant testé : police générale héritée
        assert premiere(polices['legende']) == 'Arial', (partie, polices)
    try:
        with open(os.path.join(os.environ.get('TRAME_P6_AUDIT_DIR', str(tmp_path)), 'd3b_rendu_svg.json'), 'w', encoding='utf-8') as f:
            json.dump(resultats, f, ensure_ascii=False, indent=1)
    except OSError:
        pass
