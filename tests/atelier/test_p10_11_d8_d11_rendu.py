"""P10-11 (D8 à D11) — rendu réel du Workspace (Chromium) : empilement ambigu, étiquette du dernier point chronologique, bornes
numériques unilatérales (saisies dans le VRAI menu Axes), graduations secondaires automatiques. Oracles : géométrie SVG lue,
comparaison des données avant/après, parité JS/Python de l'échelle."""
import json
import math
import re

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_p10_11_echelle_temporelle import fabriquer, cap
from test_p10_11_complements import poser, labels
from test_p10_11_menu_axes import MENU, ouvrir_menu, element, enregistrer
from test_p10_11_d2_d4_d6_rendu import chemins, rects, xy, xticks, donnees

A = [("2026-01-01", 1), ("2026-01-01", 9), ("2026-01-31", 3)]
B = [("2026-01-01", 4), ("2026-01-31", 5)]


def empiler(page, pid, mode):
    poser(page, pid, "el-combi", lambda e: e["style"].__setitem__("stacking", mode))


def ambigu(page, eid):
    return page.evaluate("id => document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg [data-dm-stack-ambiguous]`).length", eid)


def test_d8_empilement_ambigu_message_visible_aucune_agregation_donnees_intactes(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-combi']")
    for typ, mode in (("column", "stacked"), ("area", "stacked"), ("column", "percent")):
        fabriquer(page, pid, "el-combi", {"s1": A, "s2": B}, {"timeScale": "time"}, typ=typ, marqueurs=False)
        empiler(page, pid, mode)
        avant = donnees(page, pid, "el-combi")
        assert ambigu(page, "el-combi") == 1, (typ, mode)                           # avertissement effectivement présent dans le SVG
        assert not rects(page, "el-combi") and not chemins(page, "el-combi"), (typ, mode)   # rien additionné, choisi ni dessiné
        n = sum(1 for s in json.loads(avant)["series"] for p in s["cachedPoints"] if isinstance(p["y"], (int, float)))
        assert n == 5                                                               # les cinq observations restent dans le modèle
        cap(page, f"P10-11_D8_{typ}_{mode}")
    # barres horizontales empilées : même garde-fou
    fabriquer(page, pid, "el-combi", {"s1": A, "s2": B}, {"timeScale": "time"}, typ="bar", marqueurs=False)
    empiler(page, pid, "stacked")
    assert ambigu(page, "el-combi") == 1 and not rects(page, "el-combi")


def test_d8_empilements_ordinaires_et_non_empiles_inchanges(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-combi']")
    ordinaire = {"s1": [("2026-01-01", 1), ("2026-01-31", 3)], "s2": [("2026-01-01", 4), ("2026-01-31", -5)]}
    fabriquer(page, pid, "el-combi", ordinaire, {"timeScale": "time"}, typ="column", marqueurs=False)
    empiler(page, pid, "stacked")
    assert ambigu(page, "el-combi") == 0 and len(rects(page, "el-combi")) == 4        # valeurs négatives : empilement ordinaire tracé
    fabriquer(page, pid, "el-combi", {"s1": A, "s2": B}, {"timeScale": "time"}, typ="column", marqueurs=False)   # doublons sans empilement
    poser(page, pid, "el-combi", lambda e: e["style"].pop("stacking", None))
    assert ambigu(page, "el-combi") == 0 and len(rects(page, "el-combi")) == 5


def derniere_etiquette(page, eid):
    """[x, texte] des étiquettes de données (une seule attendue) et abscisses des sommets du tracé."""
    lab = page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg text.dm-workspace-chart__datalabel`)].map(t => [+t.getAttribute('x'), t.textContent])", eid)
    return lab


def etiqueter(page, pid, eid):
    poser(page, pid, eid, lambda e: e["style"].__setitem__("dataLabels", {"show": True, "lastPointOnly": True, "position": "above"}))


def test_d9_dernier_point_chronologique_courbe_et_aire(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    cas = [
        ("desordonnees", [("2026-01-31", 3), ("2026-01-01", 1), ("2026-01-02", 2)], {}, 3.0),
        ("decroissantes", [("2026-03-01", 3), ("2026-02-01", 2), ("2026-01-01", 1)], {}, 3.0),
        ("croissantes", [("2026-01-01", 1), ("2026-01-02", 2), ("2026-01-31", 3)], {}, 3.0),
        ("hors_limites", [("2026-01-31", 3), ("2026-01-01", 1), ("2026-01-02", 2)], {"max": "2026-01-02"}, 2.0),
        ("derniere_manquante", [("2026-01-31", None), ("2026-01-01", 1), ("2026-01-02", 2)], {}, 2.0),
        ("identiques", [("2026-01-31", 3), ("2026-01-31", 7), ("2026-01-01", 1)], {}, 7.0),   # même date : dernier enregistré, aucune priorité inventée
    ]
    for typ in ("line", "area"):
        for nom, pts, axe, valeur in cas:
            fabriquer(page, pid, "el-courbe", {"s1": pts}, {"timeScale": "time", **axe}, typ=typ)
            etiqueter(page, pid, "el-courbe")
            lab = derniere_etiquette(page, "el-courbe")
            assert len(lab) == 1, (typ, nom, lab)
            segs = [c for c in chemins(page, "el-courbe") if c[1] == "none"][0][2]
            assert abs(lab[0][0] - max(x for x, _ in segs)) < 0.6 or nom == "identiques", (typ, nom, lab, segs)   # étiquette sur le sommet le plus à droite
            assert lab[0][1].replace(",", ".").replace(" ", "") .startswith(str(valeur).split(".")[0]), (typ, nom, lab)
            assert [p["x"] for p in element(serveur(page, pid), "el-courbe")["content"]["series"][0]["cachedPoints"]] == [x for x, _ in pts]   # ordre enregistré intact
    cap(page, "P10-11_D9_dernier_point")
    # mode historique « index » : inchangé, dernier point = dernier enregistré
    fabriquer(page, pid, "el-courbe", {"s1": cas[0][1]}, {"timeScale": "index"})
    etiqueter(page, pid, "el-courbe")
    assert derniere_etiquette(page, "el-courbe")[0][1].startswith("2")


def non_fini(page, eid):
    """Nombre d'attributs SVG numériques NaN / Infinity dans le graphique."""
    return page.evaluate("""id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg *`)].reduce((n, e) =>
        n + [...e.attributes].filter(a => /NaN|Infinity/.test(a.value)).length, 0)""", eid)


def test_d10_bornes_unilaterales_saisies_dans_le_menu_geometrie_valide(ws):  # noqa: F811
    page, pid = ws()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage']")
    pts = [(1, 2), (5, 3), (10, 4)]
    xy(page, pid, "el-nuage", pts, {})
    avant = donnees(page, pid, "el-nuage")
    ouvrir_menu(page, "el-nuage")
    page.locator(f"{MENU} [data-dm-ax=x-min-auto]").uncheck()
    page.locator(f"{MENU} [data-dm-ax=x-min]").fill("20"); page.locator(f"{MENU} [data-dm-ax=x-min]").press("Tab")          # minimum seul, au-dessus des observations
    assert non_fini(page, "el-nuage") == 0 and not erreurs
    assert element(enregistrer(page, pid), "el-nuage")["style"]["axisX"]["min"] == 20      # borne manuelle jamais modifiée
    assert len(page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg circle[data-chart-part=series]`)]", "el-nuage")) == 0
    # maximum seul sous toutes les observations : on remet d'abord le minimum en automatique
    ouvrir_menu(page, "el-nuage")
    page.locator(f"{MENU} [data-dm-ax=x-min-auto]").check()
    page.locator(f"{MENU} [data-dm-ax=x-max-auto]").uncheck()
    page.locator(f"{MENU} [data-dm-ax=x-max]").fill("0"); page.locator(f"{MENU} [data-dm-ax=x-max]").press("Tab")
    assert non_fini(page, "el-nuage") == 0 and not erreurs
    assert element(enregistrer(page, pid), "el-nuage")["style"]["axisX"]["max"] == 0
    # deux limites incompatibles saisies dans le menu : refusées avec message visible, rien d'écrit
    ouvrir_menu(page, "el-nuage")
    page.locator(f"{MENU} [data-dm-ax=x-min-auto]").uncheck()
    page.locator(f"{MENU} [data-dm-ax=x-min]").fill("5"); page.locator(f"{MENU} [data-dm-ax=x-min]").press("Tab")
    assert "strictement inférieur" in page.locator(f"{MENU} [data-dm-ax=x-limit-hint]").inner_text()
    assert element(enregistrer(page, pid), "el-nuage")["style"]["axisX"]["min"] != 5
    page.keyboard.press("Escape")
    assert non_fini(page, "el-nuage") == 0 and not erreurs
    assert donnees(page, pid, "el-nuage") == avant                                  # données intactes
    cap(page, "P10-11_D10_bornes_unilaterales")


def test_d10_parite_js_python_de_l_echelle_et_donnees_chargees_inverses(ws):  # noqa: F811
    import sys
    sys.path.insert(0, ".")
    from trame import export_graphiques as G
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage']")
    cas = [([1, 5, 10], 20, None, None), ([1, 5, 10], None, 0, None), ([1, 5, 10], 4, 6, None), ([1, 5, 10], None, -5, None), ([3, 3, 3], None, None, None),
           ([0], None, None, None), ([-3, -2], -9, None, None), ([1e-12, 2e-12], None, 1e-9, None), ([5], 5, None, None), ([7, 13], 7, 13, 2), ([7, 13], 7, 13, 100000)]
    for vals, mini, maxi, pas in cas:
        js = page.evaluate("([v, a, b, s]) => { const r = DeckMaker.workspace.charts.computeScale(v, false, a, b, a !== null || b !== null, s === null ? undefined : s); return [r.min, r.max, r.ticks.length > 1 ? r.ticks[1] - r.ticks[0] : null]; }",
                           [vals, mini, maxi, pas])
        py = G.echelle(vals, False, mini, maxi, pas)
        assert all(math.isfinite(v) for v in js[:2]) and js[1] > js[0], (vals, mini, maxi, js)
        assert abs(js[0] - py[0]) < 1e-9 * max(1, abs(py[0])) and abs(js[1] - py[1]) < 1e-9 * max(1, abs(py[1])), (vals, mini, maxi, js, py)
        if js[2] is not None:
            assert abs(js[2] - py[2]) < 1e-9 * max(1, abs(py[2])), (vals, mini, maxi, js, py)
    # deux bornes incompatibles (données déjà chargées, sans passer par le menu) : marquée invalide, géométrie finie, message, aucune exception
    r = page.evaluate("() => DeckMaker.workspace.charts.computeScale([1, 5], false, 10, 4, true)")
    assert r["invalid"] is True and r["max"] > r["min"] and r["min"] == 10
    for pts, axe in (([], {}), ([(5, 5)], {"min": 4, "max": 6}), ([(1, 2), (5, 3)], {"min": 20, "max": 30}), ([(-8, -1), (-2, -3)], {"max": -4})):
        xy(page, pid, "el-nuage", pts, axe)
        assert non_fini(page, "el-nuage") == 0
