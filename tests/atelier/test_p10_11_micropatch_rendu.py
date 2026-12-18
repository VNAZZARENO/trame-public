"""P10-11 micro-patch final — rendu réel du Workspace : doublons hors fenêtre (D8-C), garde-fous numériques extrêmes avec parité
JS/Python (D10-B), trois modes de graduations secondaires saisis dans le VRAI menu Axes (D11-B). Oracles : géométrie SVG lue,
attributs non finis, nombre de graduations dessinées, projet enregistré."""
import json
import math

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_p10_11_echelle_temporelle import fabriquer, cap
from test_p10_11_complements import poser
from test_p10_11_menu_axes import MENU, ouvrir_menu, element, enregistrer
from test_p10_11_d2_d4_d6_rendu import rects, xy, xticks, donnees
from test_p10_11_d8_d11_rendu import ambigu, non_fini, empiler

A = [("2026-01-01", 1), ("2026-01-01", 9), ("2026-01-31", 3)]
B = [("2026-01-01", 4), ("2026-01-31", 5)]


def minors(page):
    return page.evaluate("id => document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg line[data-dm-minor]`).length", "el-nuage")


def test_d8c_doublons_hors_fenetre_le_workspace_trace_la_periode_affichee(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-combi']")
    fabriquer(page, pid, "el-combi", {"s1": A, "s2": B}, {"timeScale": "time", "min": "2026-01-02"}, typ="column", marqueurs=False)
    empiler(page, pid, "stacked")
    assert ambigu(page, "el-combi") == 0 and len(rects(page, "el-combi")) >= 2          # période affichée sans ambiguïté : tracée normalement
    avant = donnees(page, pid, "el-combi")
    assert sum(1 for s in json.loads(avant)["series"] for p in s["cachedPoints"]) == 5   # observations hors période conservées (l'export, lui, est bloqué)
    fabriquer(page, pid, "el-combi", {"s1": A, "s2": B}, {"timeScale": "time", "min": "2026-01-01"}, typ="column", marqueurs=False)
    empiler(page, pid, "stacked")
    assert ambigu(page, "el-combi") == 1                                                  # doublons visibles : message


def test_d10b_garde_fous_extremes_parite_js_python_et_rendu(ws):  # noqa: F811
    import sys
    sys.path.insert(0, ".")
    from trame import export_graphiques as G
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage']")
    cas = [([1, 5], 1e16, None), ([1, 5], None, -1e16), ([1e16, 2e16], 1e16, None), ([5, 5], None, None), ([1e15], 1e15, None),
           ([-1e16], None, -1e16), ([3], 1e16 + 2, None), ([1e-300], None, None), ([1, 5], 20, None), ([1, 5], None, 0), ([1000, 2000], 5000, None)]
    for vals, mini, maxi in cas:
        js = page.evaluate("([v, a, b]) => { const r = DeckMaker.workspace.charts.computeScale(v, false, a, b, a !== null || b !== null); return [r.min, r.max, r.ticks.length, r.invalid]; }", [vals, mini, maxi])
        py = G.echelle(vals, False, mini, maxi)
        assert math.isfinite(js[0]) and math.isfinite(js[1]) and js[1] > js[0] and js[2] <= 1000 and js[3] is False, (vals, mini, maxi, js)
        assert abs(js[0] - py[0]) <= 1e-9 * max(1, abs(py[0])) and abs(js[1] - py[1]) <= 1e-9 * max(1, abs(py[1])), (vals, mini, maxi, js, py)
    # non représentable : échelle invalide signalée, géométrie finie
    r = page.evaluate("() => DeckMaker.workspace.charts.computeScale([1], false, 1.797e308, null, true)")
    assert r["invalid"] is True and r["max"] > r["min"]
    # bornes manuelles très grandes dans le vrai graphique : aucun attribut NaN / Infinity, la page répond
    for axe in ({"min": 1e16}, {"max": -1e16}, {"min": 1e15, "max": 1e15 + 2}):
        xy(page, pid, "el-nuage", [(1, 2), (5, 3)], axe)
        assert non_fini(page, "el-nuage") == 0, axe
    # axe Y : même fonction partagée, comportements ordinaires inchangés
    y = page.evaluate("() => { const r = DeckMaker.workspace.charts.computeScale([2, 4, 6], true, null, null); return [r.min, r.max]; }")
    assert y == [0, 6]


def test_d11b_trois_modes_dans_le_menu_retrocompatibilite_undo_f5(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage']")
    pts = [(7, 2), (10, 3), (13, 4)]
    xy(page, pid, "el-nuage", pts, {"min": 7, "max": 13})
    ouvrir_menu(page, "el-nuage")
    mode = lambda: page.locator(f"{MENU} [data-dm-ax=x-minor-mode]")
    assert mode().input_value() == "none" and minors(page) == 0                           # ancien graphique sans réglage : aucune secondaire
    # modifier UNIQUEMENT le principal n'active pas le secondaire
    page.locator(f"{MENU} [data-dm-ax=x-major-auto]").uncheck()
    page.locator(f"{MENU} [data-dm-ax=x-major-step]").fill("2"); page.locator(f"{MENU} [data-dm-ax=x-major-step]").press("Tab")
    assert xticks(page, "el-nuage") == ["7", "9", "11", "13"] and minors(page) == 0
    ouvrir_menu(page, "el-nuage")
    assert mode().input_value() == "none"
    mode().select_option("auto")
    assert minors(page) == 3 and xticks(page, "el-nuage") == ["7", "9", "11", "13"]       # 8, 10, 12 (moitié du principal, hors principales)
    cap(page, "P10-11_D11B_mode_automatique")
    mode().select_option("custom")
    assert page.locator(f"{MENU} [data-dm-ax=x-minor-step]").is_enabled()
    page.locator(f"{MENU} [data-dm-ax=x-minor-step]").fill("0.5"); page.locator(f"{MENU} [data-dm-ax=x-minor-step]").press("Tab")
    assert minors(page) == 13
    cap(page, "P10-11_D11B_mode_personnalisee")
    ouvrir_menu(page, "el-nuage")
    page.locator(f"{MENU} [data-dm-ax=x-minor-step]").fill("0"); page.locator(f"{MENU} [data-dm-ax=x-minor-step]").press("Tab")   # invalide : refusé
    ouvrir_menu(page, "el-nuage")
    assert minors(page) == 13 and mode().input_value() == "custom"
    mode().select_option("none")
    assert minors(page) == 0 and xticks(page, "el-nuage") == ["7", "9", "11", "13"]       # les principales restent indépendantes
    cap(page, "P10-11_D11B_mode_aucune")
    page.keyboard.press("Escape")
    ticks = element(enregistrer(page, pid), "el-nuage")["style"]["axisX"]["ticks"]
    assert ticks["minorMode"] == "none" and "minorStep" not in ticks and ticks["majorStep"] == 2
    # Annuler / Rétablir
    page.locator(".dm-workspace-slide [data-dm-element-id='el-nuage']").click()
    page.keyboard.press("Control+z")
    assert minors(page) == 13                                                              # retour au personnalisé
    page.keyboard.press("Control+y")
    assert minors(page) == 0
    # F5 : le mode est conservé
    enregistrer(page, pid)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage'] svg")
    assert minors(page) == 0
    # ancien graphique V83 (objet ticks sans minorMode ni intervalle) : secondaire automatique conservé ; ancien personnalisé conservé
    xy(page, pid, "el-nuage", pts, {"min": 7, "max": 13, "ticks": {"majorStep": 2}})
    assert minors(page) == 3
    xy(page, pid, "el-nuage", pts, {"min": 7, "max": 13, "ticks": {"majorStep": 2, "minorStep": 0.5}})
    assert minors(page) == 13
    xy(page, pid, "el-nuage", pts, {"min": 7, "max": 13, "ticks": {"majorStep": 2, "minorMode": "none", "minorStep": 0.5}})
    assert minors(page) == 0                                                               # mode explicite prioritaire
