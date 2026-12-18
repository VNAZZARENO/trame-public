"""P10-10 D4 — parité de la zone de tracé : rectangle RÉELLEMENT dessiné par le Workspace (chart-render.js, data-chart-parts) contre le rectangle que
l'export Python déduit des marges effectives (export_graphiques._zone_estimee rect=True) ; tolérance fixée AVANT la mesure : 4 pt par bord.
Données synthétiques."""
import json
import os
from pathlib import Path

import pytest

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element
from test_p10_01_correctifs_d1_d10 import modifier_el
from trame import export_graphiques as eg

TOL = 4.0   # pt, par bord (fixée avant les mesures)
W, H = 320.0, 220.0
CAS = [("auto", None), ("compactes", {"mode": "compact", "top": 6, "right": 6, "bottom": 6, "left": 6}),
       ("larges", {"mode": "large", "top": 28, "right": 28, "bottom": 28, "left": 28}),
       ("asym", {"mode": "custom", "top": 40, "right": 8, "bottom": 10, "left": 50})]


@pytest.mark.parametrize("type_", ["column", "line", "area", "bar"])
def test_zone_workspace_contre_estimation_export(app, type_):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", kind=type_, w=W / 960, h=H / 540)])
    bilan = {}
    for nom, m in CAS:
        modifier_el(page, pid, "ga", "e.style.chartMargins = %s; if (!e.style.chartMargins) delete e.style.chartMargins;" % json.dumps(m))
        e = element(page, pid, "ga")
        plot = page.evaluate("""() => JSON.parse(document.querySelector('.dm-workspace-slide [data-dm-element-id="ga"] svg.dm-workspace-chart').getAttribute('data-chart-parts')).plot""")
        trame_pt = [plot[0] * W, plot[1] * H, (plot[0] + plot[2]) * W, (plot[1] + plot[3]) * H]
        noms = [s["label"] for s in e["content"]["series"]]
        st = dict(e["style"], _niveauTextes=eg.niveau_repli(e["style"], e["content"], W, H))
        L, T, R, B = eg._zone_estimee(st, type_, noms, e["content"], W, H, st["_niveauTextes"], rect=True)
        ecarts = [abs(a - b) for a, b in zip(trame_pt, [L, T, R, B])]
        bilan[nom] = {"zone_trame_pt": [round(v, 1) for v in trame_pt], "zone_export_pt": [round(v, 1) for v in (L, T, R, B)], "ecarts_pt": [round(v, 1) for v in ecarts]}
    d = os.environ.get("TRAME_P6_AUDIT_DIR")
    if d:
        Path(d, f"parite_zone_{type_}.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    pires = {k: max(v["ecarts_pt"]) for k, v in bilan.items()}
    assert all(p <= TOL for p in pires.values()), (type_, pires, bilan)
