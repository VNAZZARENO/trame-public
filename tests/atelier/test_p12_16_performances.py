"""P12-16 — performances de rendu avant / après sur des données IDENTIQUES (synthétiques).

« Avant » = ce que produisait le défaut mensuel (dernière observation de chaque mois, calculée ICI) ; « après » = toutes les observations.
Mesures : temps de rendu réel dans le Workspace (rechargement + courbes tracées), tas JavaScript, RAM système ; écrites dans un JSON de preuve
(variable P12_16_MESURES). Garde-fous : aucun gel (rendu < 20 s), pas de croissance mémoire anormale (tas < 400 Mo).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from test_p12_16_fidelite_graphique import app_sans_donnees, clip_app, eid_de, poser, series_synthetiques, tracees  # noqa: F401
from test_phase5_sidebar_donnees import trame  # noqa: F401

CAS = [(250, 4), (750, 4), (2500, 4), (5000, 8)]
MESURES = os.environ.get("P12_16_MESURES")


def mensuel(pts):
    par_mois = {}
    for d, v in pts:
        par_mois[d[:7]] = (d, v)
    return list(par_mois.values())


def tas(page):
    return page.evaluate("() => (performance.memory ? performance.memory.usedJSHeapSize : 0) / 1048576")


@pytest.mark.parametrize("n,nb", CAS)
def test_rendu_avant_apres(clip_app, n, nb):
    import psutil
    page, pid = clip_app()
    page.context.add_init_script("window.__lt = []; try { new PerformanceObserver(l => l.getEntries().forEach(e => window.__lt.push(e.duration))).observe({ entryTypes: ['longtask'] }); } catch (e) {}")
    complet = series_synthetiques(n, nb)
    resultats = {}
    for mode, series in (("avant_mensuel", {k: mensuel(v) for k, v in complet.items()}), ("apres_toutes_observations", complet)):
        t0 = time.perf_counter()
        poser(page, pid, series)
        page.wait_for_function(f"() => document.querySelectorAll('.dm-workspace-slide path[data-chart-part=series]').length >= {len(series)}")
        rendu = time.perf_counter() - t0
        t1 = time.perf_counter()
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        stable = time.perf_counter() - t1
        traces = {k: tracees(page, eid_de(series, k), k) for k in series}
        taches = page.evaluate("() => window.__lt || []")                                                                   # tâches longues (> 50 ms) du chargement : gel de l'interface
        t2 = time.perf_counter()
        page.locator(".dm-workspace-slide [data-dm-element-id='fid1']").click(position={"x": 4, "y": 4})                    # interaction : sélection du graphique
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        selection = time.perf_counter() - t2
        resultats[mode] = {"points_par_serie": {k: len(v) for k, v in series.items()}, "points_traces": traces, "rendu_s": round(rendu, 3),
                           "frame_apres_rendu_s": round(stable, 3), "tache_longue_max_ms": round(max(taches or [0])), "selection_graphique_s": round(selection, 3), "tas_js_mo": round(tas(page), 1), "ram_systeme_pct": psutil.virtual_memory().percent}
        assert traces == {k: len(v) for k, v in series.items()}, (mode, traces)
        assert rendu < 20, (mode, rendu)                                                                                   # aucun gel
        assert resultats[mode]["tas_js_mo"] < 400, resultats[mode]
    # surcoût justifié : proportionnel au nombre d'observations conservées (pas de croissance quadratique)
    a, b = resultats["avant_mensuel"]["rendu_s"], resultats["apres_toutes_observations"]["rendu_s"]
    assert b < max(8 * a, 12), (a, b)
    if MESURES:
        p = Path(MESURES)
        p.parent.mkdir(parents=True, exist_ok=True)
        cumul = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        cumul[f"{n}x{nb}"] = resultats
        p.write_text(json.dumps(cumul, indent=1, ensure_ascii=False), encoding="utf-8")
